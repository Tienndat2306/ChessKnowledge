"""Offline, resumable Lichess archive enrichment. One transaction per translation pair."""
import argparse
from collections import Counter
import csv
import json
import os
from pathlib import Path

from sqlalchemy import create_engine, text

from . import collection, review
from .collection.bulk import checksum, storage
from .ingest import Lesson, digest
from .puzzle_engine import MODEL, analyze, engine, facts, plan, record
from .settings import database_url
from .teaching import edition


def originals(conn, job, pair):
    policy = collection.permitted(conn, job["source_id"])
    review.require_rights(conn, policy.source_id)
    if not policy.feed or policy.feed.kind != "lichess_archive":
        raise ValueError("archive_required")
    if conn.scalar(text("SELECT 1 FROM puzzle_evidence WHERE concept_id=:c"),
                   dict(c=pair[0]["concept_id"])):
        return None
    for item in pair:
        row = conn.execute(text("""
            SELECT r.payload, r.status, r.revision FROM revisions r
            WHERE r.document_id=:d AND r.revision=1 AND EXISTS (
              SELECT 1 FROM batch_items b WHERE b.batch_id=:batch AND b.document_id=r.document_id
              AND b.revision=r.revision)
              AND NOT EXISTS (SELECT 1 FROM revisions WHERE document_id=:d AND revision>1)
        """), dict(d=item["document_id"], batch=job["batch_id"])).first()
        if not row or row.status != "validated" or row.payload != Lesson.model_validate(item).model_dump():
            return None
    return policy


def save(conn, job, pair, evidence):
    conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
    policy = originals(conn, job, pair)
    if not policy:
        return False
    if evidence["facts"] != facts(pair[0]["example"]):
        raise ValueError("changed_facts")
    data = [edition(item, evidence["meta"], evidence["facts"], evidence["focus"],
                    evidence["analysis"]) | dict(revision=2) for item in pair]
    write_pair(conn, policy, data, job["run_id"], evidence["row"], "puzzle-1")
    conn.execute(text("""
        INSERT INTO puzzle_evidence(batch_id,concept_id,en_doc,vi_doc,revision,evidence)
        VALUES (:batch,:concept,:en,:vi,2,CAST(:data AS jsonb))
    """), dict(batch=job["batch_id"], concept=pair[0]["concept_id"], en=pair[0]["document_id"],
               vi=pair[1]["document_id"], data=json.dumps(evidence)))
    return True


def write_pair(conn, policy, data, parent, row, parser):
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True).encode()
    sha = digest(raw)
    run = digest(f"{policy.source_id}:{sha}:{parser}".encode())
    batch = "enrich-"+run[:32]
    conn.execute(text("""
        INSERT INTO imports(run_id,source_id,raw_digest,original,parser_revision,stage,checkpoint,counts)
        VALUES (:run,:source,:sha,:raw,:parser,'parsed',CAST(:parent AS jsonb),
                '{"parsed": 2,"rejected": 0}')
    """), dict(run=run, source=policy.source_id, sha=sha, raw=raw,
               parser=parser, parent=json.dumps(dict(parent=parent, row=row))))
    for n, item in enumerate(data, 1):
        if not collection.lesson_row(conn, policy, dict(batch_id=batch,run_id=run), item, n):
            raise ValueError("unchanged_pair")
    if list(review.validate(conn, batch).values()) != ["validated", "validated"]:
        raise ValueError("invalid_pair")


def snapshot(db, root, batch):
    with db.begin() as conn:
        job = collection.job_info(conn, batch)
        if not job or job["stage"] != "complete":
            raise ValueError("completed_batch_required")
        source = job["source_id"]
        policy = collection.permitted(conn, source)
        review.require_rights(conn, source)
        if not policy.feed or policy.feed.kind != "lichess_archive":
            raise ValueError("archive_required")
        path = storage(root, source, job["run_id"], "original")
        if checksum(path) != job["raw_digest"]:
            raise ValueError("snapshot_changed")
    return job, path


def enrich(db, root, batch, *, use_model=False, limit=100):
    if not 1 <= limit <= 10000:
        raise ValueError("invalid_limit")
    job, path = snapshot(db, root, batch)
    counts = Counter()
    with engine() as sf, path.open(encoding="utf8") as lines:
        for number, line in enumerate(lines, 1):
            try:
                pair, meta = record(line, job["source_id"])
            except (ValueError, csv.Error):
                counts["invalid"] += 1
                continue
            with db.begin() as conn:
                if not originals(conn, job, pair):
                    counts["skipped"] += 1
                    continue
            example = pair[0]["example"]
            f = facts(example)
            results = analyze(sf, example)
            evidence = results | dict(row=number, meta=meta, facts=f, focus=plan(f, use_model),
                                      planner=MODEL if use_model else "rules", parent=job["raw_digest"])
            with db.begin() as conn:
                written = save(conn, job, pair, evidence)
            counts["created" if written else "skipped"] += 1
            if counts["created"] == limit:
                break
    return dict(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch")
    parser.add_argument("--local-model", action="store_true")
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    db = create_engine(database_url())
    try:
        print(json.dumps(enrich(db, Path(os.environ["SK_DATA_ROOT"]), args.batch,
                                use_model=args.local_model, limit=args.limit)))
    finally:
        db.dispose()
