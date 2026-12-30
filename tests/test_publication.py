"""No real reviews. Test two bilingual releases in disposable PostgreSQL only."""
import json

import pytest
from sqlalchemy import text

from senseiknowledge import review
from senseiknowledge.ingest import ingest
from senseiknowledge.teaching_batch import enroll_batch
from test_dashboard import admin
from test_enrichment import PG, WIKI
from test_postgres import db, http, lookup
from test_teaching import CHECKS


def setup_pairs(db):
    with db.begin() as conn:
        for path in (WIKI / "fork", WIKI / "pin"):
            manifest = json.loads((path / "manifest.json").read_text("utf8"))
            ingest(conn, path)
            review.grant(conn, manifest["source_id"], "Disposable test grant")
            review.validate(conn, manifest["batch_id"])
            enroll_batch(conn, manifest["batch_id"])


def assess(admin, concept):
    row = admin.get("/admin/lesson/" + concept + ".en/1").raise_for_status().json()
    return dict(concept=concept, en=1, vi=1, previous=row["teaching"]["id"], checks=CHECKS,
                reason="Disposable test", approve_pair=row["teaching"]["token"])


def selection(admin):
    plan = admin.get("/admin/publication").raise_for_status().json()
    return dict(active=plan["active"], reason="Test release",
                selected={row["concept"]: row["token"] for row in plan["items"]})


@PG
def test_checked_release(db, admin, http):
    setup_pairs(db)
    assert not selection(admin)["selected"]
    fork, pin = "chess.wiki.fork", "chess.wiki.pin"
    data = assess(admin, fork)
    assert admin.post("/admin/assessment", json=data | dict(checks=CHECKS | dict(accuracy=False))).status_code == 409
    assert admin.post("/admin/assessment", json=data | dict(approve_pair="0" * 64)).status_code == 409
    assert admin.get("/admin/publication").json()["pending"] == 2
    assert admin.post("/admin/assessment", json=data).is_success
    assert admin.post("/admin/assessment", json=data).status_code == 409
    one = selection(admin)
    assert list(one["selected"]) == [fork] and one["active"] is None
    assert admin.post("/admin/assessment", json=assess(admin, pin)).is_success
    both = selection(admin)
    assert set(both["selected"]) == {fork, pin}
    assert admin.post("/admin/publication", json=both | dict(selected={})).status_code == 422
    invalid = both | dict(selected=both["selected"] | {pin: "bad"})
    assert admin.post("/admin/publication", json=invalid).status_code == 409
    assert selection(admin) == both
    assert http.get("/health/ready").status_code == 503
    response = admin.post("/admin/publication", json=both).raise_for_status().json()
    assert response["pairs"] == 2
    assert not selection(admin)["selected"]
    assert admin.post("/admin/publication", json=one).json()["detail"] == "stale_release"
    assert len(admin.get("/admin/release/" + response["release"]).json()) == 4
    for lang, query in (("vi", "đòn chĩa mã"), ("en", "knight fork"), ("vi", "ghim quân"), ("en", "pin")):
        hit = lookup(http, language=lang, query=query)["hits"][0]
        assert hit["language"] == lang
    with db.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM releases")) == 1
        assert conn.scalar(text("SELECT count(*) FROM review_events WHERE action='approve'")) == 4
        assert conn.scalar(text("SELECT count(*) FROM review_events WHERE action='publish_pair'")) == 2


@PG
@pytest.mark.parametrize("change", ["rights", "review", "source", "example", "digest"])
def test_any_changed_evidence_blocks_whole_release(db, admin, change):
    setup_pairs(db)
    for concept in ("chess.wiki.fork", "chess.wiki.pin"):
        assert admin.post("/admin/assessment", json=assess(admin, concept)).is_success
    data = selection(admin)
    with db.begin() as conn:
        if change == "rights":
            review.revoke(conn, "wikipedia.pin")
        elif change == "review":
            from senseiknowledge.review.quality import assess as reassess
            last = conn.scalar(text("SELECT max(id) FROM teaching_reviews"))
            reassess(conn, "chess.wiki.pin", 1, 1, last, "Test", "New assessment", CHECKS)
        elif change == "source":
            conn.execute(text("UPDATE sources SET attribution='Other' WHERE source_id='wikipedia.pin'"))
        elif change == "example":
            conn.execute(text("UPDATE examples SET final_fen='bad' WHERE document_id='chess.wiki.pin.en'"))
        else:
            conn.execute(text("UPDATE revisions SET normalized_digest=repeat('a',64) WHERE document_id='chess.wiki.pin.en'"))
    assert admin.post("/admin/publication", json=data).status_code == 409
    with db.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM releases")) == 0
        assert conn.scalar(text("SELECT count(*) FROM chunks")) == 0
