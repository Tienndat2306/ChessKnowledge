import json
import os
from pathlib import Path

import httpx
import pytest
from sqlalchemy import text

from senseiknowledge import collection, review
from senseiknowledge.collection.feeds import archive_rows
from senseiknowledge.enrichment import enrich
from senseiknowledge.ingest import ingest
from senseiknowledge.puzzle_engine import facts, plan, record
from senseiknowledge.puzzle_quality import evaluate
from senseiknowledge.teaching import edition
from test_dashboard import admin
from test_feeds import META, due, web, tick
from test_postgres import db

PG = pytest.mark.skipif(os.getenv("SK_TEST_POSTGRES") != "1", reason="Disposable PostgreSQL")
ROW = ("p1,rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2,"
       "d8h4 g1h3,900,71,90,100,opening,https://lichess.org/game/12345678#3,,")
MATE = ("p2,rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR w KQkq - 0 2,"
        "g2g4 d8h4,904,72,96,50,mate mateIn1,https://lichess.org/game/12345678#3,Test,")
WIKI = Path(__file__).resolve().parents[1]/"fixtures"/"wiki"


def test_metadata_facts_and_invalid_model(monkeypatch):
    pair, meta = record(MATE, "test")
    f = facts(pair[0]["example"])
    assert meta["rating"] == 904 and meta["openings"] == ["Test"]
    assert f["side"] == "black" and f["mates"] == ["Qh4#"] and f["mate"]
    assert plan(f, False) == "mate"
    with pytest.raises(ValueError, match="unverified_focus"):
        edition(pair[0], meta, f, "promotion", [])
    def post(*args, **kwargs):
        return httpx.Response(200, request=httpx.Request("POST","http://localhost"),
                              json={"response":json.dumps({"focus":"made up"})})
    monkeypatch.setattr(httpx.Client, "post", post)
    with pytest.raises(ValueError, match="unverified_focus"):
        plan(f, True)
    with pytest.raises(ValueError):
        record(ROW,"test")
    with pytest.raises(ValueError):
        record(MATE.replace("lichess.org","example.com"), "test")


def test_fork_pin_mate_and_black_numbering():
    def fixture(name):
        data = json.loads(next(WIKI.glob("*/"+name+".en.json")).read_text("utf8"))
        return facts(data["example"])
    assert len(fixture("fork")["events"][0]["targets"]) == 2
    assert fixture("pin")["events"][0]["pins"] == ["e7"]
    assert fixture("smothered")["mate"]
    assert facts(record(MATE,"test")[0][0]["example"])["line"] == "2...Qh4#"


def test_unseen_skips_known_and_in_file_duplicates():
    zstd = pytest.importorskip("zstandard")
    block = zstd.ZstdCompressor().compress(b"p1,a\np2,b\np2,c\np3,d\n")
    assert list(archive_rows(iter([block]), 2, {"lichess.puzzle.7031"})) == [b"p2,b\n",b"p3,d\n"]
    with pytest.raises(ValueError):
        list(archive_rows(iter([block]), 4, set()))


@PG
def test_enrich_restart_evidence_revocation_and_next(db, admin, web, tmp_path):
    zstd = pytest.importorskip("zstandard")
    calls,responses = web
    def serve(data):
        responses.append(("application/zstd", zstd.ZstdCompressor().compress(data.encode()), 200))
    serve(MATE+"\n")
    assert admin.post("/admin/feeds",json=META|dict(kind="lichess_archive", rows=1)).is_success
    assert tick(db,tmp_path)
    batch = admin.get("/admin/catalog/feeds").json()[0]["batch_id"]
    assert enrich(db,tmp_path,batch) == {"created":1}
    assert enrich(db,tmp_path,batch) == {"skipped":1}
    result = evaluate(db,tmp_path,batch,deep=True)[0]
    assert result["mate"] == 1 and result["deep_differences"] == 0
    with pytest.raises(ValueError, match="missing_embedding_rights"):
        evaluate(db,tmp_path,batch,semantic=True)
    doc="lichess.puzzle.7032.vi"
    old=admin.get("/admin/lesson/"+doc+"/1").raise_for_status().json()
    new=admin.get("/admin/lesson/"+doc+"/2").raise_for_status().json()
    assert old.get("puzzle") is None and old["status"]=="validated"
    assert new["puzzle"]["meta"]["id"]=="p2" and new["status"]=="validated"
    assert "Qh4#" in new["payload"]["text"] and new["payload"]["example"]==old["payload"]["example"]
    assert admin.get("/admin/summary").json()["library"]["total"]==1
    due(db)
    serve(MATE.replace("904","920")+"\n")
    assert tick(db,tmp_path)
    due(db)
    serve(MATE+"\n"+MATE.replace("p2,","p3,")+"\n")
    job=collection.collect(db,tmp_path,"daily","batch2",unseen=True)
    assert job["counts"]["lessons"]==2 and len(calls)==3
    with db.begin() as conn:
        assert conn.scalar(text("SELECT count(*) FROM revisions"))==6
        assert not conn.scalar(text("SELECT count(*) FROM releases"))
        review.revoke(conn,"daily")
        assert not conn.scalar(text("SELECT count(*) FROM puzzle_evidence"))
        assert collection.job_info(conn,batch)["stage"]=="retired"
    with pytest.raises(ValueError,match="completed_batch_required"):
        enrich(db,tmp_path,batch)


@PG
def test_wiki_cards(db):
    with db.begin() as conn:
        for path in WIKI.glob("*/manifest.json"):
            manifest=json.loads(path.read_text("utf8"))
            assert "oldid=" in manifest["attribution"] and "CC BY-SA" in manifest["attribution"]
            assert ingest(conn,path.parent)==ingest(conn,path.parent)
            review.grant(conn,manifest["source_id"],"Disposable test")
            assert set(review.validate(conn,manifest["batch_id"]).values())=={"validated"}
        assert conn.scalar(text("SELECT count(*) FROM examples"))==12
        assert not conn.scalar(text("SELECT count(*) FROM releases"))
