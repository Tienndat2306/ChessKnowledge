"""The collector tests use original, anonymous inputs and no external website."""
import json
import os

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import text

from conftest import ROOT
from test_postgres import db, http, approve, lookup
from senseiknowledge import collection, review
from senseiknowledge.collection import bulk, connectors
from senseiknowledge.collection.connectors import Policy
from senseiknowledge.ingest import ingest

POSTGRES = pytest.mark.skipif(os.getenv("SK_TEST_POSTGRES") != "1", reason="Requires isolated PostgreSQL")
SOURCE = "synthetic.collection"
GAME = dict(kind="game", moves_uci=["e2e4", "e7e5"], result="*")
NEXT = dict(GAME, moves_uci=["d2d4", "d7d5"])
PROFILE = dict(concept_id="chess.demo", language="vi", topic="endgame", title="Tàn cuộc")
HTML = """<html><head><title>Skip</title></head><article><nav>Menu</nav>
<p>Trong tàn cuộc, hãy giữ vua an toàn.</p><script>alert(0)</script>
<p>Thử tìm <strong>ô tốt</strong> cho vua.</p><footer>Copyright</footer></article></html>"""


def policy(**options):
    return Policy.model_validate(dict(source_id=SOURCE, owner="Test owner", attribution="Synthetic only",
        locator="inbox/games.jsonl", evidence="disposable-test", format="jsonl", storage=True,
        display=True) | options)


def put(root, *rows):
    path = root/"inbox/games.jsonl"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(b"".join((r if isinstance(r, bytes) else json.dumps(r).encode()) + b"\n" for r in rows))
    return path


def lesson(language):
    item = json.loads((ROOT/"fixtures/seed"/f"{language}.json").read_text("utf8"))
    return item | {"source_id": SOURCE, "concept_id": "chess.demo", "document_id": "chess.demo."+language}


@pytest.mark.parametrize("options", [
    dict(locator="../other"), dict(locator="http://example.org/page"),
    dict(locator="https://a:b@example.org/"), dict(locator="https://example.org/?key=x"),
    dict(evidence="unknown"), dict(storage=False), dict(format="pdf"), dict(max_bytes=0),
    dict(locator="inbox/a/b"), dict(interval_seconds=0),
])
def test_policy(options):
    with pytest.raises(ValidationError):
        policy(**options)


def test_anonymous_standard_game():
    assert bulk.game_row(GAME)[-1] == 2
    for row in [GAME | {"white": "person"}, GAME | {"moves_uci": ["0000"]},
                GAME | {"moves_uci": ["a1a7"]},
                GAME | {"moves_uci": ["f2f3", "e7e5", "g2g4", "d8h4"]}]:
        with pytest.raises(ValueError):
            bulk.game_row(row)


def test_document_extractors(tmp_path):
    path = tmp_path / "sample"
    path.write_text(HTML, encoding="utf8")
    rules = policy(format="html", profile=PROFILE)
    assert connectors.extract_document(path, rules) == "Trong tàn cuộc, hãy giữ vua an toàn.\nThử tìm ô tốt cho vua."
    for bad in ("<p>No article</p>", HTML + HTML, "<article>No close"):
        path.write_text(bad, encoding="utf8")
        with pytest.raises(ValueError):
            connectors.extract_document(path, rules)
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=300)
    rules = policy(format="pdf", profile=PROFILE)
    writer.write(path)
    with pytest.raises(ValueError):
        connectors.extract_document(path, rules)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 11 Tf 10 100 Td (Study the king.) Tj ET")
    page[NameObject("/Contents")] = content
    writer.write(path)
    assert connectors.extract_document(path, rules) == "Study the king."


@POSTGRES
def test_resume_quarantine_and_revoke(db, http, tmp_path):
    path = put(tmp_path, GAME, b"{bad", b"\xff", GAME, GAME | {"name": "reject"},
               GAME | {"moves_uci": ["a1a3"]}, NEXT, lesson("en"), lesson("vi"), lesson("vi"),
               b"x" * (256*1024+1))
    with db.begin() as conn:
        collection.register(conn, policy())
        collection.register(conn, policy())
    first = collection.collect(db, tmp_path, SOURCE, "mixed", rows=2, max_parts=1)
    assert first["checkpoint"]["row"] == 2 and first["stage"] == "collecting"
    with db.connect() as conn:
        with pytest.raises(ValueError):
            bulk.stats(conn, tmp_path, "mixed")
        with pytest.raises(ValueError):
            review.publish(conn, "mixed")
    with pytest.raises(ValueError):
        collection.collect(db, tmp_path, SOURCE, "different")
    path.unlink()
    job = collection.collect(db, tmp_path, SOURCE, "mixed", rows=2)
    assert job["stage"] == "complete" and job["checkpoint"]["row"] == 11
    assert job["counts"] == dict(games=2, duplicates=1, rejected=6, lessons=2)
    assert [r["reason"] for r in job["rejects"]] == [
        "invalid_json", "invalid_utf8", "invalid_schema", "illegal_move", "duplicate_document", "row_too_large"]
    assert collection.collect(db, tmp_path, SOURCE, "mixed") == job
    with db.begin() as conn:
        assert bulk.stats(conn, tmp_path, "mixed")["results"] == {"*": 2}
        assert len(review.batch_rows(conn, "mixed")) == 2
        with pytest.raises(ValueError):
            review.publish(conn, "mixed")
        review.validate(conn, "mixed")
        approve(conn, "mixed")
        release = review.publish(conn, "mixed")
        conn.execute(text("CREATE TABLE eval_embeddings AS SELECT chunk_id FROM chunks"))
    assert lookup(http)["hits"][0]["source_id"] == SOURCE
    with db.begin() as conn:
        review.revoke(conn, SOURCE)
        assert conn.scalar(text("SELECT count(*) FROM eval_embeddings")) == 0
        conn.execute(text("DROP TABLE eval_embeddings"))
        with pytest.raises(ValueError):
            review.activate(conn, release)
        with pytest.raises(ValueError):
            bulk.stats(conn, tmp_path, "mixed")
    assert lookup(http)["status"] == "no_match"
    with db.connect() as conn:
        assert collection.retire(conn, tmp_path, SOURCE)["removed"] == 3
        assert collection.retire(conn, tmp_path, SOURCE)["removed"] == 0
    with pytest.raises(ValueError):
        collection.collect(db, tmp_path, SOURCE, "mixed")


@POSTGRES
def test_crash_after_file_before_commit(db, tmp_path, monkeypatch):
    put(tmp_path, GAME, NEXT)
    with db.begin() as conn:
        collection.register(conn, policy(display=False))
    original = collection.write_part

    def crash(*args):
        original(*args)
        raise RuntimeError("simulated interruption")

    with monkeypatch.context() as patch:
        patch.setattr(collection, "write_part", crash)
        with pytest.raises(RuntimeError, match="interruption"):
            collection.collect(db, tmp_path, SOURCE, "break", rows=1)
    with db.connect() as conn:
        assert collection.status(conn, "break")["checkpoint"]["offset"] == 0
        assert not conn.scalar(text("SELECT count(*) FROM game_keys"))
    job = collection.collect(db, tmp_path, SOURCE, "break", rows=1)
    assert collection.collect(db, tmp_path, SOURCE, "same") == job
    assert job["counts"]["games"] == 2
    put(tmp_path, NEXT, GAME, dict(GAME, moves_uci=["b1c3"]))
    changed = collection.collect(db, tmp_path, SOURCE, "changed")
    assert changed["counts"]["duplicates"] == 2
    with db.connect() as conn:
        assert bulk.stats(conn, tmp_path, "changed")["games"] == 1
        bulk.part_path(tmp_path, changed, 1).write_bytes(b"tampered")
        with pytest.raises(ValueError, match="changed_partition"):
            bulk.stats(conn, tmp_path, "changed")


@POSTGRES
def test_permission_boundaries_and_original_digest(db, tmp_path):
    with db.begin() as conn:
        collection.register(conn, policy(storage=False, display=False))
    with pytest.raises(ValueError, match="not_authorized"):
        collection.collect(db, tmp_path, SOURCE, "denied")
    assert not (tmp_path/"sk05").exists()
    other = "other"
    with db.begin() as conn:
        collection.register(conn, policy(source_id=other))
    put(tmp_path, GAME, NEXT)
    job = collection.collect(db, tmp_path, other, "pending", rows=1, max_parts=1)
    bulk.storage(tmp_path, other, job["run_id"], "original").write_bytes(b"changed")
    with pytest.raises(ValueError, match="snapshot_changed"):
        collection.collect(db, tmp_path, other, "pending")
    with db.begin() as conn:
        conn.execute(text("UPDATE sources SET expires_at=now()"))
    with pytest.raises(ValueError, match="not_authorized"):
        collection.collect(db, tmp_path, other, "pending")


@POSTGRES
def test_web_snapshot_in_review_flow(db, tmp_path, monkeypatch):
    from contextlib import contextmanager
    locator = "https://example.org/lesson"
    rules = policy(locator=locator, profile=PROFILE, format="html", display=False)
    with db.begin() as conn:
        collection.register(conn, rules)
    calls = []

    @contextmanager
    def get(client, method, url, **kwargs):
        calls.append(str(url))
        assert method == "GET" and url.host == "93.184.216.34" and not kwargs["follow_redirects"]
        assert kwargs["headers"]["Host"] == kwargs["extensions"]["sni_hostname"] == "example.org"
        yield httpx.Response(200, stream=httpx.ByteStream(HTML.encode()), headers={"Content-Type": "text/html"})

    monkeypatch.setattr(httpx.Client, "stream", get)
    monkeypatch.setattr(connectors, "public_host", lambda url: "93.184.216.34")
    monkeypatch.setenv("SK_ALLOW_WEB", "1")
    job = collection.collect(db, tmp_path, SOURCE, "article")
    assert job["counts"]["lessons"] == 1
    assert collection.collect(db, tmp_path, SOURCE, "article") == job
    with pytest.raises(ValueError, match="request_interval"):
        collection.collect(db, tmp_path, SOURCE, "article2")
    assert calls == ["https://93.184.216.34/lesson"]
    with db.begin() as conn:
        assert review.validate(conn, "article") == {"row-1.json": "missing_rights"}
        review.grant(conn, SOURCE, "separate test display approval")
        assert review.validate(conn, "article") == {"row-1.json": "validated"}
        row, = review.batch_rows(conn, "article")
        assert "ô tốt" in row["payload"]["text"] and "alert" not in row["payload"]["text"]
        assert row["locator"].startswith(locator)


@pytest.mark.parametrize("code,size", [(302, 0), (200, 9), (429, 0)])
def test_no_redirect_or_oversize_download(tmp_path, monkeypatch, code, size):
    from contextlib import contextmanager
    rules = policy(locator="https://example.org/lesson", max_bytes=8)
    monkeypatch.delenv("SK_ALLOW_WEB", raising=False)
    with pytest.raises(ValueError, match="web_collector_disabled"):
        list(connectors.blocks(rules, tmp_path))

    @contextmanager
    def get(*args, **kwargs):
        assert kwargs["follow_redirects"] is False
        yield httpx.Response(code, stream=httpx.ByteStream(b"x"*size), headers={"Content-Type": "text/plain"})

    monkeypatch.setattr(httpx.Client, "stream", get)
    monkeypatch.setattr(connectors, "public_host", lambda url: "93.184.216.34")
    monkeypatch.setenv("SK_ALLOW_WEB", "1")
    with pytest.raises(ValueError):
        connectors.acquire(rules, tmp_path, tmp_path/"partial")


@POSTGRES
@pytest.mark.parametrize("language,query", [
    ("en", "Can a pawn promote on b8 after a7?"),
    ("vi", "Tốt a7 phong cấp trên b8 được không?"),
])
def test_shared_squares_do_not_establish_promotion(db, http, tmp_path, language, query):
    with db.begin() as conn:
        collection.register(conn, policy())
    item = lesson(language)
    item.pop("example")
    body = "A pawn on a7 guards b8." if language == "en" else "Tốt a7 kiểm soát b8."
    for n, suffix in enumerate(("", "\n\nAlternative · axb8=N", " axb8=N")):
        batch = f"test-promo-{n}"
        put(tmp_path, item | dict(revision=n + 1, text=body + suffix))
        collection.collect(db, tmp_path, SOURCE, batch)
        with db.begin() as conn:
            review.validate(conn, batch)
            approve(conn, batch)
            review.publish(conn, batch)
        assert bool(lookup(http, query=query, language=language)["hits"]) == (n == 2)


@POSTGRES
def test_rebuild_keeps_other_source_and_rollback_cannot_restore(db, http, tmp_path):
    with db.begin() as conn:
        ingest(conn, ROOT / "fixtures/seed")
        review.grant(conn, "original.openings", "test")
        review.validate(conn, "seed")
        approve(conn, "seed")
        review.publish(conn, "seed")
        collection.register(conn, policy())
    item = lesson("en")
    item.pop("example")
    put(tmp_path, item | dict(title="Rook endgame", topic="endgame", aliases=[],
                              text="In a rook endgame, check for active squares."))
    job = collection.collect(db, tmp_path, SOURCE, "added")
    with db.begin() as conn:
        review.validate(conn, "added")
        approve(conn, "added")
        both = review.publish(conn, "added")
        assert job["run_id"] in review.batch_rows(conn, "added")[0]["locator"]
    assert lookup(http, query="rook endgame", language="en")["hits"]
    with db.begin() as conn:
        review.revoke(conn, SOURCE)
        active = conn.execute(text("SELECT release_id,manifest FROM releases WHERE active")).one()
        assert active.release_id != both
        assert "chess.demo.en" not in active.manifest["members"]
        assert len(active.manifest["members"]) == 2
    assert lookup(http)["hits"] and not lookup(http, query="rook endgame", language="en")["hits"]
    with db.begin() as conn:
        review.activate(conn, both)
    assert lookup(http)["hits"] and not lookup(http, query="rook endgame", language="en")["hits"]


@POSTGRES
def test_bad_pdf_does_not_create_a_partial_lesson(db, tmp_path):
    with db.begin() as conn:
        collection.register(conn, policy(format="pdf", profile=PROFILE))
    put(tmp_path, b"truncated document")
    job = collection.collect(db, tmp_path, SOURCE, "bad-pdf")
    assert job["counts"]["rejected"] == 1 and job["counts"]["lessons"] == 0
    with db.connect() as conn:
        assert not conn.scalar(text("SELECT count(*) FROM revisions"))
        with pytest.raises(ValueError):
            review.publish(conn, "bad-pdf")


@POSTGRES
def test_body_phrase_outranks_repeated_alias_in_another_chunk(db, http, tmp_path):
    with db.begin() as conn:
        collection.register(conn, policy())
    item = lesson("en")
    item.pop("example")
    intro = "A passed piece is protected. A pawn advances. " * 23
    target = "A passed pawn has no enemy pawns ahead on its file or either adjacent file."
    put(tmp_path, item | dict(title="Pawn lessons", topic="endgame", aliases=["passed pawn"],
                              text=intro + "\n\n" + target + " Consider the king. " * 10))
    collection.collect(db, tmp_path, SOURCE, "sections")
    with db.begin() as conn:
        review.validate(conn, "sections")
        approve(conn, "sections")
        review.publish(conn, "sections")
    hit, = lookup(http, query="passed pawn", language="en")["hits"]
    assert target in hit["text"] and hit["chunk_id"].endswith("c02")


@POSTGRES
def test_alias_cannot_impersonate_lichess_id(db, http, tmp_path):
    with db.begin() as conn:
        collection.register(conn, policy())
    put(tmp_path, lesson("en") | dict(aliases=["001w5"], text="An unrelated lesson."))
    collection.collect(db, tmp_path, SOURCE, "alias-collision")
    with db.begin() as conn:
        review.validate(conn, "alias-collision")
        approve(conn, "alias-collision")
        review.publish(conn, "alias-collision")
    assert not lookup(http, query="Lichess 001w5", language="en")["hits"]
