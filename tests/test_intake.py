"""Private import workflow with disposable files, permissions and PostgreSQL."""
import json
import os

import pytest
from sqlalchemy import text

from test_dashboard import admin
from test_postgres import db, SEED
from senseiknowledge import collection
from senseiknowledge.collection import connectors

pytestmark = pytest.mark.skipif(os.getenv("SK_TEST_POSTGRES") != "1", reason="Disposable PostgreSQL")
BASE = "/admin/intake"
PROFILE = dict(concept_id="chess.lesson", title="Bài học", language="vi", topic="tactics")
META = dict(source_id="local.notes", owner="Author", attribution="Test", evidence="Test rights",
            storage=True, display=True, format="md", filename="lesson.md", profile=PROFILE)
BODY = "# Mục tiêu\nDùng vua chặn tốt thông.".encode()


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("SK_DATA_ROOT", str(tmp_path))
    monkeypatch.setenv("SK_ALLOW_WEB", "0")
    return tmp_path


def upload(client, meta, raw):
    prepared = client.post(BASE+"/prepare", json=meta)
    assert prepared.is_success, prepared.text
    ticket = prepared.json()["ticket"]
    response = client.post(f"{BASE}/{ticket}/upload", content=raw,
                           headers={"content-type": "application/octet-stream"})
    assert response.is_success, response.text
    return response.json()


def commit(client, preview):
    response = client.post(f"{BASE}/{preview['ticket']}/commit", json={})
    assert response.is_success, response.text
    batch = response.json()["batch_id"]
    return client.get(f"{BASE}/progress/{batch}").raise_for_status().json()


def test_preview_consent_dedup_and_review(root, db, admin):
    for change in (dict(storage=False), dict(evidence="unknown"), dict(filename="../lesson.md"),
                   dict(expires="2000-01-01T00:00:00Z"), dict(url="file:///tmp/input")):
        assert admin.post(BASE+"/prepare", json=META | change).is_client_error
    view = upload(admin, META, BODY)
    assert "Dùng vua" in view["samples"][0]["text"]
    assert admin.get("/admin/catalog/sources").json() == []
    assert admin.post(f"{BASE}/{view['ticket']}/discard", json={}).is_success
    assert admin.post(f"{BASE}/{view['ticket']}/commit", json={}).is_client_error
    view = upload(admin, META, BODY)
    result = commit(admin, view)
    assert result["stage"] == "complete" and result["counts"]["lessons"] == 1
    assert result["lessons"][0]["status"] == "validated"
    assert admin.post(f"{BASE}/{view['ticket']}/commit", json={}).is_client_error
    assert not admin.get("/admin/catalog/releases").json()
    assert not admin.get("/admin/catalog/schedules").json()
    dup = upload(admin, META | dict(source_id="second"), BODY)
    assert dup["duplicate"] and admin.post(f"{BASE}/{dup['ticket']}/commit", json={}).is_client_error
    with db.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM sources")) == 1
    assert next(root.rglob("original")).read_bytes() == BODY


def test_dataset_json_and_permissions(root, db, admin):
    game = json.dumps(dict(kind="game", moves_uci=["e2e4"], result="*")).encode()
    meta = META | dict(format="jsonl", filename="data.jsonl", profile=None, display=False)
    raw = b"\n".join([game, game, b"{bad row"])
    result = commit(admin, upload(admin, meta, raw))
    assert result["counts"] == dict(lessons=0, games=1, duplicates=1, rejected=1)
    assert result["rejects"][0]["row_no"] == 3
    doc = (SEED/"en.json").read_bytes()
    meta.update(source_id="original.openings", format="json", filename="en.json")
    result = commit(admin, upload(admin, meta, doc))
    assert result["lessons"][0]["status"] == "draft"
    assert not admin.get("/admin/lesson/chess.opening.scholars_mate.en/1").json()["eligible"]


def test_remote_preview_is_bound_to_approved_snapshot(root, db, admin, monkeypatch):
    meta = META | dict(filename=None, url="https://example.org/lesson", format="html", web_consent=True)
    assert admin.post(BASE+"/prepare", json=meta).is_client_error
    monkeypatch.setenv("SK_ALLOW_WEB", "1")
    assert admin.post(BASE+"/prepare", json=meta | dict(web_consent=False)).is_client_error
    calls = []
    def fake(policy, root):
        calls.append(policy.locator)
        yield b"<article><p>Test text.</p><script>ignore</script></article>"
    monkeypatch.setattr(connectors, "blocks", fake)
    preview = admin.post(BASE+"/prepare", json=meta).raise_for_status().json()
    assert preview["samples"][0]["text"] == "Test text."
    assert commit(admin, preview)["lessons"][0]["status"] == "validated"
    assert calls == [meta["url"]]
    assert admin.get("/admin/catalog/schedules").json()[0]["locator"] == meta["url"]


def test_resume_from_saved_row(root, db, admin, monkeypatch):
    collect = collection.collect

    def interrupted(engine, directory, source, batch, **_):
        collect(engine, directory, source, batch, rows=1, max_parts=1)
        raise OSError("interrupted")

    meta = META | dict(format="jsonl", filename="games.jsonl", profile=None)
    body = b'{"kind":"game","moves_uci":["e2e4"],"result":"*"}\ninvalid'
    monkeypatch.setattr(collection, "collect", interrupted)
    job = commit(admin, upload(admin, meta, body))
    assert job["outcome"] == "collection_failed" and job["checkpoint"]["row"] == 1
    batch = job["batch_id"]
    monkeypatch.setattr(collection, "collect", collect)
    assert admin.post(f"{BASE}/{batch}/resume", json={}).is_success
    job = admin.get(f"{BASE}/progress/{batch}").raise_for_status().json()
    assert job["outcome"] == "complete" and job["checkpoint"]["row"] == 2
    assert job["counts"] == dict(games=1, rejected=1, duplicates=0, lessons=0)
    assert admin.post(f"{BASE}/other/resume", json={}).is_client_error


def test_upload_limits_and_structured_markdown(root, db, admin):
    meta = META | dict(profile=None)
    prepared = admin.post(BASE+"/prepare", json=meta).raise_for_status().json()
    path = f"{BASE}/{prepared['ticket']}/upload"
    assert admin.post(path, json={}).status_code == 403
    assert admin.post(path, content=b"x"*(prepared["max_bytes"]+1),
                      headers={"content-type":"application/octet-stream"}).status_code == 413
    assert admin.post(path, content=BODY, headers={"content-type":"application/octet-stream"}).is_client_error
    header = dict(PROFILE, source_id=meta["source_id"], document_id="chess.lesson.vi", revision=1,
                  difficulty="beginner", domain="chess")
    raw = b"---\n"+json.dumps(header).encode()+b"\n---\n"+BODY
    result = commit(admin, upload(admin, meta, raw))
    assert result["lessons"][0]["status"] == "validated"
    other = META | dict(source_id="different", profile=PROFILE | dict(concept_id="different"))
    preview = upload(admin, other, BODY)
    assert preview["samples"][0]["identical"] and not preview["duplicate"]


def test_bilingual_example_is_one_unpublished_concept(root, db, admin):
    data = (SEED.parent/"intake"/"rook-file.jsonl").read_bytes()
    meta = META | dict(format="jsonl", source_id="example.rook-file", profile=None, filename="rook-file.jsonl")
    preview = upload(admin, meta, data)
    assert [row["language"] for row in preview["samples"]] == ["en", "vi"]
    job = commit(admin, preview)
    assert [row["status"] for row in job["lessons"]] == ["validated", "validated"]
    assert admin.get("/admin/summary").json()["library"]["bilingual"] == 1
    assert admin.get("/admin/catalog/releases").json() == []
