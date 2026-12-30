"""SK-06 tests use only temporary databases and synthetic permissions."""
import json
import os
import secrets

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text

from conftest import ROOT
from test_postgres import db, http, lookup, approve, SEED, SOURCE, DOC
from senseiknowledge import review, collection
from senseiknowledge.admin_password import hash_password, verify_password
from senseiknowledge.collection.connectors import Policy
from senseiknowledge.dashboard import create_app
from senseiknowledge.dashboard.scheduler import tick
from senseiknowledge.ingest import ingest

PG = pytest.mark.skipif(os.getenv("SK_TEST_POSTGRES") != "1", reason="Disposable PostgreSQL only")
HEADERS = {"X-SK-Admin": "1"}


@pytest.fixture
def admin(monkeypatch):
    password = secrets.token_hex(16)
    monkeypatch.setenv("SK_ADMIN_PASSWORD_HASH", hash_password(password))
    with TestClient(create_app(), base_url="http://127.0.0.1", headers=HEADERS) as c:
        result = c.post("/admin/login", json=dict(name="Admin", password=password))
        assert result.json() == {"name":"Admin"} and password not in result.text
        assert "HttpOnly" in result.headers["set-cookie"] and "SameSite=strict" in result.headers["set-cookie"]
        yield c


def test_personal_password(monkeypatch):
    password = secrets.token_hex(9)
    encoded = hash_password(password)
    assert encoded != hash_password(password)
    assert password not in encoded and verify_password(password, encoded)
    assert not verify_password(password + " ", encoded)
    monkeypatch.setenv("SK_DB_PASSWORD", secrets.token_hex(32))
    monkeypatch.setenv("SK_ADMIN_TOKEN", secrets.token_hex(32))
    for invalid in ("", password, encoded[:-1]):
        monkeypatch.setenv("SK_ADMIN_PASSWORD_HASH", invalid)
        with pytest.raises(ValueError):
            create_app()
    monkeypatch.setenv("SK_ADMIN_PASSWORD_HASH", encoded)
    with TestClient(create_app(), base_url="http://localhost", headers=HEADERS) as client:
        assert client.post("/admin/login", json=dict(name="Reviewer", password=password)).status_code == 401
        assert client.post("/admin/login", json=dict(name="admin", password=password)).status_code == 401
        assert client.post("/admin/login", json=dict(name="Admin", token=os.environ["SK_ADMIN_TOKEN"])).status_code == 422
        assert client.post("/admin/login", json=dict(name="Admin", password=os.environ["SK_ADMIN_TOKEN"])).status_code == 401
        assert client.post("/admin/login", json=dict(name="Admin", password=encoded)).status_code == 401
        assert client.post("/admin/login", json=dict(name="Admin", password=password)).is_success
        assert encoded not in client.get("/").text


def test_private_app_is_separate(monkeypatch):
    token = secrets.token_hex(32)
    monkeypatch.setenv("SK_DB_PASSWORD", secrets.token_hex(32))
    monkeypatch.setenv("SK_READ_TOKEN", token)
    monkeypatch.setenv("SK_ADMIN_PASSWORD_HASH", hash_password(token))
    with pytest.raises(ValueError):
        create_app()
    monkeypatch.setenv("SK_ADMIN_PASSWORD_HASH", hash_password(secrets.token_hex(16)))
    with TestClient(create_app(), base_url="http://localhost") as c:
        assert c.get("/").headers["cache-control"] == "no-store"
        assert c.get("/admin/summary").status_code == 401
        assert c.get("/admin/catalog/history").status_code == 401
        assert c.get("/admin/summary", headers={"host": "example.org"}).status_code == 400
        data = dict(name="Admin", password=token)
        assert c.post("/admin/login", json=data).status_code == 403
        assert c.post("/admin/login", json=data, headers=HEADERS).status_code == 401
        assert c.post("/admin/login", json=data, headers=HEADERS | {"sec-fetch-site":"cross-site"}).status_code == 403
        assert c.post("/v1/retrieve", json={}, headers=HEADERS).status_code == 405
        assert token not in c.post("/admin/login", json={"extra":token}, headers=HEADERS).text


@PG
def test_library_groups_before_filtering_and_paging(db, admin, monkeypatch):
    from senseiknowledge.dashboard import library

    with db.begin() as conn:
        ingest(conn, SEED)
        ingest(conn, ROOT / "fixtures/foundations")

    def lessons(**params):
        return admin.get("/admin/lessons", params=params).raise_for_status().json()

    counts = admin.get("/admin/summary").json()["library"]
    assert counts == dict(total=6, editions=12, bilingual=6, missing=0, en=6, vi=6)
    en, vi = lessons(preferred="en"), lessons(preferred="vi")
    assert len(en) == len(vi) == len({r["concept_id"] for r in en}) == 6
    assert [r["concept_id"] for r in en] == [r["concept_id"] for r in vi]
    assert all(r["language"] == "en" and r["total"] == 6 for r in en)
    assert all(r["language"] == "vi" and r["has_peer"] for r in vi)
    matches = lessons(preferred="en", q="Tốt thông")
    expected = [v["concept_id"] for v in vi if "tốt thông" in v["title"].lower()]
    assert matches and [r["concept_id"] for r in matches] == expected
    assert all(r["language"] == "en" and r["total"] == len(expected) for r in matches)
    assert not lessons(language="missing")
    monkeypatch.setattr(library, "PAGE", 2)
    assert [r for offset in (0, 2, 4) for r in lessons(preferred="en", language="bilingual", offset=offset)] == en


@PG
def test_review_inspect_edit_publish_rollback(db, admin, http):
    with db.begin() as conn:
        ingest(conn, SEED)
        review.grant(conn, SOURCE, "temporary evidence")
        review.validate(conn, "seed")
        approve(conn, "seed")
        first = review.publish(conn, "seed")
    probe = dict(query="bẫy khai cuộc", language="vi", domain="chess")
    assert admin.get("/admin/summary").json()["active"] == first
    assert admin.get("/admin/summary").json()["name"] == "Admin"
    assert len(admin.get("/admin/lessons?language=vi").json()) == 1
    found = admin.post("/admin/inspect", json=probe).json()
    hit, = found["hits"]
    view = found["preview"]
    assert view["status"] == "excerpt" and view["excerpt"] == hit["text"]
    assert "[1]" in view["message"] and view["citation"]["chunk_id"] == hit["chunk_id"]
    assert view["citation"]["attribution"] == hit["attribution"]
    assert " con " in admin.post("/admin/inspect", json=probe | dict(address="con")).json()["preview"]["message"]
    assert admin.post("/admin/inspect", json=probe | dict(address="unknown")).status_code == 422
    for query in ("Tỷ lệ thắng trong bẫy khai cuộc", "Nhập thành", "Chiếu hết bốn nước tại a3"):
        rejected = admin.post("/admin/inspect", json=probe | dict(query=query)).json()
        assert not rejected["hits"] and not rejected["preview"]["citation"]
        assert "excerpt" not in rejected["preview"]
    assert hit["chunk_id"] == lookup(http)["hits"][0]["chunk_id"]
    assert hit["exact"] and hit["score"] > 0 and hit["reviewer"] == "test-only"
    assert hit["permission_evidence"] == "temporary evidence"
    lesson = admin.get(f"/admin/lesson/{DOC}/1").json()
    assert len(lesson["versions"]) == 2 and len(lesson["positions"]) == 8
    edit = {k:lesson["payload"].get(k) for k in ("title","aliases","text","example")}
    edit.update(intents=[])
    payload = dict(document_id=DOC, revision=1, status="published", reason="Test correction")
    def change(action, **kw):
        return admin.post("/admin/change", json=payload | dict(action=action) | kw)
    assert change("edit", edit=edit).json() == {"detail":"unchanged"}
    edit.update(text="Bài đã sửa. " + edit["text"])
    assert change("edit", edit=edit).json() == {"result":"2"}
    row, = admin.get("/admin/lessons?preferred=en&status=draft").json()
    assert row["language"] == "en" and row["status"] == "published" and row["peer_status"] == "draft"
    row, = admin.get("/admin/lessons?preferred=vi").json()
    assert row["revision"] == 2 and row["total"] == 1
    assert admin.get("/admin/summary").json()["library"]["editions"] == 2
    assert change("edit", edit=edit).status_code == 409
    assert lookup(http)["hits"][0]["revision"] == 1
    payload.update(revision=2, status="draft")
    assert change("approve").status_code == 409
    assert change("validate").json()["result"] == "validated"
    assert change("approve", status="validated").is_success
    assert change("publish", status="approved", active="other").status_code == 409
    second = change("publish", status="approved", active=first).json()["result"]
    assert second != first and lookup(http)["hits"][0]["text"].startswith("Bài đã sửa")
    assert len(admin.get("/admin/release/"+second).json()) == 2
    data = dict(action="rollback", target=first, active=second, reason="restore")
    assert admin.post("/admin/operate", json=data).is_success
    assert lookup(http)["hits"][0]["revision"] == 1
    assert admin.post("/admin/operate", json=data).status_code == 409
    assert change("withdraw", revision=1, status="published").is_success
    assert not lookup(http)["hits"]
    assert admin.post("/admin/inspect", json=probe).json()["preview"]["citation"] is None
    with db.begin() as conn:
        review.revoke(conn, SOURCE)
    assert not admin.get(f"/admin/lesson/{DOC}/1").json()["payload"]
    assert admin.post("/admin/operate", json=data | dict(target=second,active=first)).status_code == 409
    assert [r["action"] for r in admin.get("/admin/catalog/history").json()] == [
        "withdraw","rollback","publish","approve","validate","edit"]
    assert admin.post("/admin/logout", json={}).is_success
    assert admin.get("/admin/lessons").status_code == 401


@PG
def test_single_review_scope_and_grant(db, admin):
    with db.begin() as conn:
        ingest(conn, SEED)
    grant = dict(action="grant", target=SOURCE, reason="disposable verification")
    assert admin.post("/admin/operate", json=grant).is_success
    assert admin.get("/admin/catalog/history").json()[0]["actor"] == "Admin"
    assert admin.get("/admin/catalog/sources").json()[0]["eligible"]
    data = dict(document_id=DOC, revision=1, status="draft", reason="sample")
    assert admin.post("/admin/change", json=data | dict(action="validate")).is_success
    assert admin.post("/admin/change", json=data | dict(action="quarantine", status="validated")).is_success
    assert admin.get("/admin/summary").json()["counts"] == dict(draft=1, quarantined=1)


@PG
def test_create_missing_translation_and_release_pair(db, admin, http, tmp_path):
    manifest = json.loads((SEED / "manifest.json").read_text(encoding="utf8"))
    (tmp_path / "manifest.json").write_text(json.dumps(manifest | {"files": ["en.json"]}), encoding="utf8")
    (tmp_path / "en.json").write_bytes((SEED / "en.json").read_bytes())
    with db.begin() as conn:
        ingest(conn, tmp_path)
        review.grant(conn, SOURCE, "temporary display rights")
        review.validate(conn, "seed")
        approve(conn, "seed")
    en = DOC[:-2] + "en"
    original, = admin.get("/admin/lessons?preferred=vi&language=missing").json()
    assert not original["has_peer"] and original["language"] == "en"
    assert admin.get("/admin/summary").json()["library"]["missing"] == 1
    vi = json.loads((SEED / "vi.json").read_text(encoding="utf8"))
    edit = {k: vi[k] for k in ("title", "text", "example", "aliases")}
    data = dict(document_id=en, revision=1, status="approved", reason="synthetic translation permission")
    def change(action, **kw):
        return admin.post("/admin/change", json=data | dict(action=action) | kw)
    assert change("translate", edit=edit | {"intents":[]}).json() == {"result": DOC + "/1"}
    assert admin.get("/admin/lessons?language=missing").json() == []
    assert change("translate", edit=edit | {"intents":[]}).status_code == 409
    translated = admin.get(f"/admin/lesson/{DOC}/1").json()
    assert translated["concept_id"] == vi["concept_id"] and translated["status"] == "draft"
    assert translated["locator"] == "fixtures/seed/en.json"
    assert change("publish_pair", peer_revision=1).status_code == 409
    assert change("validate", document_id=DOC, status="draft").is_success
    assert change("approve", document_id=DOC, status="validated").is_success
    assert change("publish_pair", peer_revision=2).status_code == 409
    assert not admin.get("/admin/catalog/releases").json()
    release = change("publish_pair", peer_revision=1).json()["result"]
    assert len(admin.get("/admin/catalog/releases").json()) == 1
    assert all(v["live"] for v in admin.get(f"/admin/lesson/{en}/1").json()["versions"])
    for language, query in (("vi", "bẫy khai cuộc"), ("en", "Scholar's Mate"), ("vi", "bẫy khai cuộc")):
        result = lookup(http, language=language, query=query)
        hit, = result["hits"]
        assert result["release_id"] == release and hit["concept_id"] == vi["concept_id"]
        assert hit["language"] == language
    assert change("withdraw", document_id=DOC, status="published").is_success
    assert not lookup(http)["hits"]
    assert lookup(http, language="en", query="Scholar's Mate")["hits"]


@PG
def test_scheduler_never_publishes(db, admin, tmp_path):
    policy = Policy(source_id="job", owner="Demo", locator="inbox/source.jsonl", format="jsonl",
                    evidence="test", attribution="Demo", storage=True, display=True)
    with db.begin() as conn:
        collection.register(conn, policy)
    (tmp_path/"inbox").mkdir()
    content = json.loads((SEED/"en.json").read_text(encoding="utf8"))
    (tmp_path/policy.locator).write_text(json.dumps(content | {"source_id":"job"}), encoding="utf8")
    data = dict(action="schedule",target="job",minutes=20,immediate=True,reason="test")
    assert admin.post("/admin/operate", json=data).is_success
    with db.begin() as other:
        other.execute(text("SELECT source_id FROM collection_schedules FOR UPDATE"))
        assert not tick(db, tmp_path)
    assert tick(db, tmp_path) and not tick(db, tmp_path)
    row, = admin.get("/admin/catalog/schedules").json()
    assert row["last_result"] == "complete"
    assert admin.get("/admin/batch/"+row["last_batch"]).json()["counts"]["lessons"] == 1
    assert admin.get("/admin/summary").json()["counts"] == {"draft":1}
    assert admin.post("/admin/operate", json=data|dict(enabled=False)).is_success
    assert not tick(db, tmp_path)
    assert admin.post("/admin/operate", json=data).is_success
    with db.begin() as conn:
        review.revoke(conn, "job")
    assert tick(db, tmp_path)
    assert not admin.get("/admin/catalog/schedules").json()[0]["enabled"]
