"""Never contact providers from the automated suite."""
import json
import os
from contextlib import contextmanager

import chess
import httpx
import pytest
from sqlalchemy import text

from senseiknowledge.collection import connectors, feeds
from senseiknowledge.dashboard.scheduler import tick
from senseiknowledge.dashboard.feeds import Registration
from test_dashboard import admin
from test_postgres import db

PG = pytest.mark.skipif(os.getenv("SK_TEST_POSTGRES") != "1", reason="Disposable PostgreSQL")
META = dict(kind="lichess_daily",source_id="daily",owner="Test",attribution="Test",evidence="Test fixtures",
            storage=True,display=True,chess=True,fetch=True,mode="once")
PUZZLE = dict(id="ab9Ce",fen=chess.STARTING_FEN,solution=["e2e4","e7e5"],themes=["opening"])


@pytest.fixture
def web(monkeypatch):
    calls = []
    responses = []
    @contextmanager
    def stream(self,method,url,**kwargs):
        calls.append((url,kwargs))
        assert method == "GET" and not kwargs["follow_redirects"]
        kind, value, status = responses.pop(0)
        yield httpx.Response(status, headers={"content-type":kind}, stream=httpx.ByteStream(value))
    monkeypatch.setenv("SK_FEED_WEB","1")
    monkeypatch.setattr(connectors,"public_host",lambda _: "93.184.216.34")
    monkeypatch.setattr(httpx.Client,"stream",stream)
    return calls,responses


def due(db):
    with db.begin() as conn:
        conn.execute(text("UPDATE collection_schedules SET enabled=true,next_at=now()"))
        conn.execute(text("UPDATE collectors SET next_request=NULL"))
        conn.execute(text("DELETE FROM collection_hosts"))


def test_chess_only():
    with pytest.raises(ValueError):
        connectors.Profile(language="vi",title="Test",topic="tactics",domain="xiangqi",concept_id="x")
    with pytest.raises(ValueError,match="invalid_puzzle"):
        list(feeds.puzzle_pair("test",chess.STARTING_FEN,[],[],"x"))


@PG
def test_consent_registration_and_pause(db, admin, monkeypatch):
    monkeypatch.setenv("SK_FEED_WEB","0")
    for change in (dict(fetch=False),dict(chess=False),dict(storage=False),dict(evidence="unknown"),
                   dict(expires="2020-01-01T00:00:00Z"),dict(targets=["https://example.org"])):
        assert admin.post("/admin/feeds",json=META|dict(mode="pause")|change).is_client_error
    assert admin.post("/admin/feeds",json=META).status_code == 409
    assert admin.post("/admin/feeds",json=META|dict(mode="pause")).is_success
    assert not admin.get("/admin/catalog/feeds").json()[0]["enabled"]
    assert admin.post("/admin/operate",json=dict(action="schedule",target="daily",minutes=1440,
                                                 reason="check",immediate=True)).is_client_error


@PG
def test_daily_and_no_player_data(db,admin,web,tmp_path):
    calls,responses=web
    responses.append(("application/json",json.dumps({"game":{"players":["Private"]},"puzzle":PUZZLE}).encode(),200))
    assert admin.post("/admin/feeds",json=META).is_success
    assert tick(db,tmp_path)
    assert not tick(db,tmp_path)
    row, = admin.get("/admin/catalog/feeds").raise_for_status().json()
    assert not row["enabled"] and row["last_result"]=="complete" and row["counts"]["lessons"]==2
    progress = admin.get("/admin/intake/progress/"+row["batch_id"]).raise_for_status().json()
    assert progress["outcome"]=="complete" and progress["scheduled"] and not progress["running"]
    assert calls[0][1]["headers"]["Host"] == "lichess.org"
    assert b"Private" not in next(tmp_path.rglob("original")).read_bytes()
    assert admin.get("/admin/summary").json()["library"]["bilingual"] == 1
    with db.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM revisions WHERE status='validated'")) == 2
        assert conn.scalar(text("SELECT count(*) FROM examples")) == 2
        assert not conn.scalar(text("SELECT count(*) FROM releases"))
    due(db)
    responses.append(("application/json",json.dumps({"puzzle":PUZZLE}).encode(),200))
    assert tick(db,tmp_path)
    assert admin.get("/admin/catalog/feeds").json()[0]["last_result"] == "unchanged"


@PG
@pytest.mark.parametrize("kind,lang,title", [("wikibooks","en","Chess/Opening"),("wikipedia","vi","Cờ vua")])
def test_wiki_revisions(db,admin,web,tmp_path,kind,lang,title):
    calls,responses=web
    data=META|dict(kind=kind,language=lang,targets=[title],mode="now",source_id="wiki")
    assert admin.post("/admin/feeds",json=data).is_client_error
    assert admin.post("/admin/feeds",json=data|dict(contact="operator@example.org")).is_success
    for n in (1,2):
        if n == 2:
            due(db)
        raw=json.dumps({"parse":{"title":title,"revid":n,"text":f"<p>Chess {n}</p><script>ignore</script>"}}).encode()
        responses.append(("application/json",raw,200))
        assert tick(db,tmp_path)
        url,options=calls[-1]
        assert url.path=="/w/api.php" and url.params["page"]==title.replace("_"," ")
        assert options["headers"]["Host"]==f"{lang}.{kind}.org"
        assert "operator@example.org" in options["headers"]["User-Agent"]
    with db.connect() as conn:
        assert conn.scalars(text("SELECT payload->>'text' FROM revisions ORDER BY revision")).all()==["Chess 1","Chess 2"]
        assert conn.scalar(text("SELECT count(*) FROM documents"))==1
        assert not conn.scalar(text("SELECT count(*) FROM releases"))


@PG
def test_article_group_is_atomic_and_spaced(db,admin,web,tmp_path):
    calls,responses=web
    data=META|dict(source_id="site",kind="article",targets=["https://example.org/a","https://example.org/b"])
    for other in ("https://example.net/b","http://example.org/b","https://example.org/b?query=1"):
        assert admin.post("/admin/feeds",json=data|dict(targets=[data["targets"][0],other])).is_client_error
    result=admin.post("/admin/feeds",json=data).raise_for_status().json()
    assert result["sources"]==["site.01","site.02"]
    assert admin.post("/admin/feeds",json=data|dict(source_id="again",targets=["https://example.org/c",
        data["targets"][1]])).status_code==409
    assert len(admin.get("/admin/catalog/sources").json())==2
    responses.append(("text/html",b"<article>Control the center.</article>",200))
    assert tick(db,tmp_path) and tick(db,tmp_path)
    assert len(calls)==1
    assert {r["last_result"] for r in admin.get("/admin/catalog/feeds").json()}=={"complete","host_wait"}


@PG
def test_archive_stream_and_first_move(db,admin,web,tmp_path):
    zstandard=pytest.importorskip("zstandard")
    calls,responses=web
    csv=f"PuzzleId,FEN,Moves,Rating,RatingDeviation,Popularity,NbPlays,Themes\nXyz12,{chess.STARTING_FEN},e2e4 e7e5,1,2,3,4,opening\nbad,line\n"
    compressed=b"\x50\x2a\x4d\x18\x04\0\0\0test"+zstandard.ZstdCompressor().compress(csv.encode())
    responses.append(("application/zstd",compressed,200))
    assert admin.post("/admin/feeds",json=META|dict(kind="lichess_archive",rows=2)).is_success
    assert tick(db,tmp_path)
    row, = admin.get("/admin/catalog/feeds").json()
    assert row["counts"]==dict(lessons=2,games=0,duplicates=0,rejected=1)
    with db.connect() as conn:
        example=conn.scalar(text("SELECT payload->'example' FROM revisions LIMIT 1"))
        assert example["moves_uci"]==["e7e5"]
        assert not chess.Board(example["start_fen"]).turn


@PG
def test_dataset_rights_and_rate_limit(db,admin,web,tmp_path):
    calls,responses=web
    data=META|dict(kind="jsonl",targets=["https://example.org/games.jsonl"],mode="now",display=False)
    assert admin.post("/admin/feeds",json=data).is_success
    responses.append(("text/plain",b"",429))
    assert tick(db,tmp_path)
    assert admin.get("/admin/catalog/feeds").json()[0]["last_result"]=="rate_limited"
    due(db)
    responses.append(("application/x-ndjson",b'{"kind":"game","moves_uci":["e2e4"],"result":"*"}\n{bad\n',200))
    assert tick(db,tmp_path)
    row,=admin.get("/admin/catalog/feeds").json()
    assert row["counts"]["games"]==row["counts"]["rejected"]==1
    due(db)
    with db.begin() as conn:
        conn.execute(text("UPDATE sources SET revoked_at=now()"))
    assert tick(db,tmp_path)
    assert len(calls)==2 and not admin.get("/admin/catalog/feeds").json()[0]["enabled"]
