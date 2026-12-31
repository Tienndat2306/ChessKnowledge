"""Serve the frozen release on loopback and probe it independently from Ky."""
import json
import os
from pathlib import Path
import sys
import time

import httpx
from sqlalchemy import create_engine, text
import uvicorn

from senseiknowledge.api import create_app
from senseiknowledge.contracts import Hit, Lookup, Result
from senseiknowledge.retrieval.lexical import ranked
from senseiknowledge.settings import database_url
from senseiknowledge.validation import replay

STUDY = json.loads(Path(__file__).with_name("study.json").read_bytes())


def service(arm):
    db = create_engine(database_url())
    groups = {"en": [], "vi": []}
    with db.begin() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        rows = conn.execute(text("""
            SELECT l.release_id, c.chunk_id, r.payload, s.attribution,
                   s.permitted_uses->>'embedding' AS embedding
            FROM releases l JOIN release_members m USING(release_id)
            JOIN revisions r USING(document_id, revision)
            JOIN chunks c USING(document_id, revision)
            JOIN eligible_sources s USING(source_id)
            WHERE l.active AND r.status='published'
            ORDER BY c.chunk_id
        """)).mappings().all()
        assert len(rows) == STUDY["editions"]
        for row in rows:
            assert row["release_id"] == STUDY["release"]
            if row["embedding"] != "true":
                continue
            p = row["payload"]
            assert p["source_id"] == "feed-5d6ad4af"
            hit = Hit(chunk_id=row["chunk_id"], attribution=row["attribution"],
                      **{k: p[k] for k in Hit.model_fields if k in p})
            groups[hit.language].append(hit)
    db.dispose()
    if arm == "lexical":
        return create_app()
    assert arm == "hybrid" and all(len(group) == 100 for group in groups.values())
    from evaluations.hybrid import fuse
    from evaluations.sk066.corpus import Vectors
    vectors = Vectors(groups)
    hits = {(h.concept_id, h.language): h for group in groups.values() for h in group}

    def hybrid(engine, query):
        with engine.connect() as conn:
            result = ranked(conn, query)
            assert result.release_id == STUDY["release"]
            choices = vectors.search(dict(lang=query.language, query=query.query))
            selected = [hits[key, query.language] for key, score in choices
                        if score >= STUDY["hybrid"]["cutoff"] and query.domain == "chess"]
            combined = fuse(result.hits, selected, query.top_k, STUDY["hybrid"]["rrf_k"])
            return Result(schema_version="1.0", request_id=query.request_id, strategy="hybrid",
                          release_id=result.release_id, status="ok" if combined else "no_match",
                          hits=combined)

    return create_app(searcher=hybrid)


def probe(arm):
    headers = {"Authorization": "Bearer " + os.environ["SK_READ_TOKEN"]}
    with httpx.Client(base_url="http://127.0.0.1:8091", headers=headers, trust_env=False) as c:
        for _ in range(90):
            try:
                if c.get("/health/ready").status_code == 200:
                    break
            except httpx.ConnectError:
                pass
            time.sleep(1)
        else:
            raise TimeoutError("Service startup failed")
        for family, _, _, en, vi, _ in STUDY["pairs"]:
            for lang, question in (("en", en), ("vi", vi)):
                key = family + "-" + lang
                req = Lookup(request_id="ky-release-" + key, language=lang, domain="chess",
                             query=question, top_k=3)
                start = time.perf_counter()
                resp = c.post("/v1/retrieve", json=req.model_dump()).raise_for_status()
                elapsed = round(1000 * (time.perf_counter() - start), 2)
                result = Result.model_validate(resp.json())
                result.check_request(req)
                assert result.release_id == STUDY["release"] and result.strategy == arm
                for hit in result.hits:
                    assert hit.example and replay(hit.example)
                print(json.dumps(dict(id=key, arm=arm, ms=elapsed, release=result.release_id,
                                      hits=[h.concept_id for h in result.hits])))


if __name__ == "__main__":
    if sys.argv[1] == "probe":
        probe(sys.argv[2])
    else:
        uvicorn.run(service(sys.argv[1]), host="127.0.0.1", port=8091, access_log=False)
