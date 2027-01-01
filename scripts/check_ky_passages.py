"""Probe the 200 published Lichess editions through retrieval and pre-generation checks."""
import argparse
import csv
import io
import json
from pathlib import Path
import sys

from verify_sk066 import ROOT, docker


def retrieve():
    from sqlalchemy import create_engine, text
    from senseiknowledge.contracts import Lookup
    from senseiknowledge.retrieval.lexical import ranked
    from senseiknowledge.settings import database_url

    with create_engine(database_url(), isolation_level="REPEATABLE READ").begin() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        for i, (code, lang, expected, revision, digest) in enumerate(json.load(sys.stdin)):
            query = Lookup(request_id=f"sk069d-probe-{i:03}", language=lang, domain="chess",
                           query="Lichess " + code, top_k=2)
            result = ranked(conn, query)
            result.check_request(query)
            hit = result.hits[0]
            assert hit.concept_id == expected and hit.revision == revision
            assert conn.scalar(text("SELECT normalized_digest FROM revisions WHERE document_id=:doc "
                                    "AND revision=:rev"), dict(doc=expected+"."+lang, rev=revision)) == digest
            print(json.dumps([code, lang, result.model_dump(mode="json")]))


def inspect_passages():
    from app.coach.intent import topic, puzzle_codes
    from app.coach.knowledge import validate_hit, Result, facts_for
    from app.coach.ky_prompt import EvidenceRequest, InsufficientEvidence
    from app.coach.ky_support import prepare

    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["puzzle", "language", "chunk_id", "id_in_text", "eligible_passages"])
    for line in sys.stdin:
        code, lang, data = json.loads(line)
        result = Result.model_validate(data)
        for hit in result.hits:
            validate_hit(hit)
        first = result.hits[0]
        question = ("Explain Lichess " if lang == "en" else "Thầy giải thích cho em bài Lichess ") + code
        subject = topic(question, lang)
        assert subject.lookup_query(lang) == "Lichess " + code
        request = EvidenceRequest(mentor="sensei_ky", intent="chat", language=lang, speaker_vi="thầy",
                                  learner_vi="em", hint_level=0, question=question, subject=subject,
                                  facts=facts_for(result, question, subject, "em"))
        try:
            allowed = prepare(request, result).allowed
        except InsufficientEvidence:
            allowed = ()
        assert all(key == first.chunk_id for key, _ in allowed)
        writer.writerow([code, lang, first.chunk_id, int(code in puzzle_codes(first.text)), len(allowed)])


def main():
    from inspect import getsource
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("admin", help="Knowledge container connected to the frozen release")
    parser.add_argument("--snapshot", type=Path, default=ROOT / "docs/SK069D-snapshot.json")
    parser.add_argument("--inventory", type=Path, default=ROOT / "docs/SK069B-release.csv")
    args = parser.parse_args()
    pins = json.loads(args.snapshot.read_bytes())
    assert docker("inspect", "--format", "{{.Image}}", args.admin).decode().strip() == pins["knowledge"]
    with args.inventory.open(encoding="utf8") as stream:
        checks = [(r["puzzle"], lang, r["concept"], int(r[lang+"_revision"]), r[lang+"_digest"])
                  for r in csv.DictReader(stream) if r["puzzle"] and r["active_editions"] == "2"
                  for lang in ("en", "vi")]
    assert len(checks) == len({row[:2] for row in checks}) == 200

    def command(func):
        return "import json,csv,sys\n" + getsource(func) + "\n" + func.__name__ + "()"

    data = docker("exec", "-i", args.admin, "python", "-c", command(retrieve),
                  input=json.dumps(checks).encode(), timeout=120)
    assert len(data.splitlines()) == len(checks)
    assert all(json.loads(row)[2]["release_id"] == pins["release"] for row in data.splitlines())
    report = docker("run", "--rm", "--pull=never", "--network=none", "-i",
                    "-e", "PYTHONPATH=/app/backend", pins["backend"], "python", "-c",
                    command(inspect_passages), input=data, timeout=120)
    assert len(list(csv.DictReader(io.StringIO(report.decode())))) == len(checks)
    sys.stdout.buffer.write(report)


if __name__ == "__main__":
    main()
