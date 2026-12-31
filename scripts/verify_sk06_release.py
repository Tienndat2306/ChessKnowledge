"""Check the SK-06 demo index and replay the SK-06.6 test set against its FastAPI app."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


CUES = {
    "chess.opening.scholars_mate": ("Scholar’s Mate", "chiếu hết bốn nước"),
    "chess.wiki.pin": ("absolute pin", "ghim quân"),
    "chess.wiki.smothered": ("smothered mate", "chiếu hết ngạt"),
    "chess.wiki.fork": ("knight fork", "đòn chĩa mã"),
    "chess.wiki.discovery": ("discovered check", "chiếu mở"),
    "chess.wiki.skewer": ("skewer", "đòn xiên"),
    "chess.wiki.zwischenzug": ("zwischenzug", "nước trung gian"),
}


def require(condition, label):
    if not condition:
        raise ValueError(label)


def run(questions):
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, text
    from senseiknowledge.api import create_app
    from senseiknowledge.contracts import Lookup, Result
    from senseiknowledge.retrieval.evidence import preview
    from senseiknowledge.retrieval.lexical import ranked
    from senseiknowledge.review.publication import verify
    from senseiknowledge.settings import database_url

    engine = create_engine(database_url(), isolation_level="REPEATABLE READ")
    with engine.begin() as conn, TestClient(create_app()) as client:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        release = conn.execute(text("SELECT release_id FROM releases WHERE active")).scalar_one()
        rows = conn.execute(text("""
            SELECT d.concept_id,d.language,r.*,s.attribution,s.permission_evidence,
                   e.variant,e.start_fen,e.moves_uci,e.moves_san,e.claim,e.final_fen,e.validation
            FROM release_members m JOIN revisions r USING(document_id,revision)
            JOIN documents d USING(document_id)
            JOIN eligible_sources s USING(source_id)
            JOIN examples e USING(document_id,revision)
            WHERE m.release_id=:release AND r.status='published' AND d.domain='chess'
        """), dict(release=release)).mappings().all()
        members = conn.scalar(text("SELECT count(*) FROM release_members WHERE release_id=:release"),
                              dict(release=release))
        require(members and members == len(rows), "Missing or ineligible release member")
        lessons = {}
        for r in rows:
            key = (r["concept_id"], r["language"])
            require(key not in lessons and r["reviewer"] and r["reason"] and r["reviewed_at"], key)
            lessons[key] = verify(r), r["attribution"]

        def inspect(req, result):
            result.check_request(req)
            require(result.release_id == release, "Release changed during verification")
            for hit in result.hits:
                lesson, attribution = lessons[hit.concept_id, req.language]
                require((hit.revision, hit.title, hit.text, hit.source_id, hit.attribution, hit.example)
                        == (lesson.revision, lesson.title, lesson.text, lesson.source_id,
                            attribution, lesson.example), hit.chunk_id)
            return preview(req, result.hits)

        concepts = sorted({concept for concept, _ in lessons})
        for concept in concepts:
            en, vi = (lessons[concept, lang][0] for lang in ("en", "vi"))
            require(en.example == vi.example and en.source_id == vi.source_id, concept)
            if concept.startswith("lichess.puzzle."):
                queries = ["Lichess " + bytes.fromhex(concept.split(".")[-1]).decode()] * 2
            else:
                queries = CUES[concept]
            for lang, query in zip(("en", "vi"), queries):
                req = Lookup(request_id="sk06-index-probe", domain="chess", language=lang, query=query)
                result = ranked(conn, req)
                view = inspect(req, result)
                require(view.get("citation") and view["citation"]["concept_id"] == concept
                        and view["excerpt"] == result.hits[0].text, (lang, query))

        path = "/v1/retrieve"
        require(client.get("/health/ready").status_code == 200, "not ready")
        require(client.post(path, json={}).status_code == 401, "missing credential accepted")
        headers = {"Authorization": "Bearer " + os.environ["SK_READ_TOKEN"]}
        require(len(questions) == 48, "unexpected test set")
        results = []
        for i, q in enumerate(questions):
            req = Lookup(request_id=f"sk06-release-{i:03}", domain="chess",
                         language=q["lang"], query=q["query"])
            response = client.post(path, json=req.model_dump(), headers=headers)
            require(response.status_code == 200, (q["id"], response.status_code))
            result = Result.model_validate(response.json())
            view = inspect(req, result)
            target = q["target"]
            top = result.hits[0].concept_id if result.hits else None
            cited = (view["citation"] or {}).get("concept_id")
            results.append(dict(id=q["id"], target=target, available=target in concepts,
                                top=top, cited=cited, status=view["status"]))
        pos = [r for r in results if r["target"]]
        neg = [r for r in results if not r["target"]]
        return dict(release=release, pairs=len(concepts), verified_editions=members,
                    positive=len(pos), available=sum(r["available"] for r in pos),
                    top1=sum(r["target"] == r["top"] for r in pos),
                    correct_citations=sum(r["target"] == r["cited"] for r in pos),
                    negative=len(neg), no_hits=sum(not r["top"] for r in neg),
                    wrong_citations=[r["id"] for r in results if r["cited"] and r["cited"] != r["target"]],
                    details=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("admin", help="Name of the SK-06 admin container")
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from evaluations.sk066.study import questions

    batch = [q for q in questions() if q["split"] == "test"]
    code = Path(__file__).read_text(encoding="utf-8")
    process = subprocess.run(["docker", "exec", "-i", args.admin, "python", "-c", code],
                             input=json.dumps(batch).encode())
    return process.returncode


if __name__ == "__main__":
    if "__file__" in globals():
        sys.exit(main())
    else:  # docker exec python -c, with the frozen questions on stdin
        report = run(json.load(sys.stdin))
        print(json.dumps(report, indent=2))
        require(not report["wrong_citations"], "Unexpected citation")
        require(report["no_hits"] == report["negative"], "Unexpected hit for a gap")
        require(report["top1"] == report["available"], "Available lesson missed at rank one")
