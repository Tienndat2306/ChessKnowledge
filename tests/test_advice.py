import json

from sqlalchemy import text

from senseiknowledge import review
from senseiknowledge.ingest import ingest
from senseiknowledge.review.advice import assess_evidence, notes
from senseiknowledge.teaching_batch import enroll_batch
from test_dashboard import admin
from test_enrichment import PG, WIKI
from test_postgres import db


def reference():
    return [dict(payload=json.loads((WIKI / "pin" / f"pin.{lang}.json").read_text("utf8")),
                 normalized_digest="not-a-real-digest", moves_uci=["a1e1"]) for lang in ("en","vi")]


def test_no_note_with_wrong_digest_or_changed_version():
    pair = reference()
    q = dict(concept_id="chess.wiki.pin", en_revision=2, vi_revision=1, base_revision=1,
             priority=True, signals={"en_vi_rank":2, "vi_en_rank":1})
    pair[0]["payload"]["text"] += " Test g6."
    result = assess_evidence(q, pair, {"engine":"old"})
    assert result["note"] is None and result["ranks"] is None and result["engine"] is None
    assert result["level"] == "check" and result["squares"] == ["g6"]
    assert "newVersion" in result["flags"]


def test_missing_engine_evidence_is_flagged():
    q = dict(concept_id="synthetic", en_revision=1, vi_revision=1, base_revision=1,
             priority=False, signals={"puzzle":"synthetic"})
    for evidence in (None, {"analysis":[],"facts":{}}):
        result = assess_evidence(q, reference(), evidence)
        assert result["level"] == "check" and "engineMismatch" in result["flags"]
        assert result["engine"] is None


def test_note_scope():
    assert len(notes()) == 11
    assert len({d for item in notes().values() for d in item["digests"]}) == 22
    for item in notes().values():
        assert item["en"] != item["vi"]
        assert all(0 < len(item[k]) < 500 for k in ("en","vi"))


@PG
def test_read_only_notes_and_rights(db, admin):
    path = WIKI/"pin"
    manifest = json.loads((path/"manifest.json").read_text("utf8"))
    with db.begin() as conn:
        ingest(conn, path)
        review.grant(conn, manifest["source_id"], "Test")
        review.validate(conn, manifest["batch_id"])
        enroll_batch(conn, manifest["batch_id"])
    url = "/admin/lessons?quality_filter=annotated"
    pair, = admin.get(url).raise_for_status().json()
    assert pair["concept_id"] == "chess.wiki.pin" and pair["outcome"] == "pending"
    for lang in ("vi", "en"):
        data = admin.get("/admin/lesson/chess.wiki.pin." + lang + "/1").raise_for_status().json()
        advice = data["teaching"]["advice"]
        assert advice["level"] == "standard" and "Re1" in advice["note"][lang]
        assert advice["ranks"] is None and advice["engine"] is None
    with db.begin() as conn:
        assert conn.scalar(text("SELECT count(*) FROM teaching_reviews")) == 0
        assert conn.scalar(text("SELECT count(*) FROM revisions WHERE status='approved'")) == 0
        review.revoke(conn, manifest["source_id"])
    assert admin.get(url).json() == []
    assert "teaching" not in admin.get("/admin/lesson/chess.wiki.pin.vi/1").json()
