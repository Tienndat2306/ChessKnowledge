"""Compare both editions before writing any SK-06.5 drafts."""
import argparse
import csv
import json
import os
from pathlib import Path
import sys

from sqlalchemy import create_engine, text

from . import collection, review
from .coaching import build
from .encoder import Encoder
from .enrichment import snapshot, write_pair
from .indexing import chunks
from .ingest import Lesson
from .puzzle_quality import evaluate, measure_pairs
from .settings import database_url


def track(conn, pair, signals, priority):
    en, vi = pair
    if (en["concept_id"] != vi["concept_id"] or en["source_id"] != vi["source_id"]
            or en["revision"] != vi["revision"] or [en["language"],vi["language"]] != ["en","vi"]
            or not en["example"] or en["example"] != vi["example"]):
        raise ValueError("unpaired_revisions")
    conn.execute(text("""
        INSERT INTO teaching_cases(concept_id,source_id,en_doc,vi_doc,base_revision,signals,priority)
        VALUES (:c,:source,:en,:vi,:rev,CAST(:signals AS jsonb),:priority)
    """), dict(c=en["concept_id"],source=en["source_id"], en=en["document_id"], vi=vi["document_id"],
               rev=en["revision"], signals=json.dumps(signals), priority=priority))


def enroll_batch(conn, batch):
    """Explicitly include an existing batch of aligned, validated reference lessons."""
    conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
    pairs = {}
    for row in review.batch_rows(conn, batch):
        item = row["payload"]
        if not item or row["status"] != "validated":
            raise ValueError("validated_pair_required")
        review.require_rights(conn, row["source_id"])
        pairs.setdefault(item["concept_id"], []).append(item)
    count = 0
    for concept, pair in pairs.items():
        if conn.scalar(text("SELECT 1 FROM teaching_cases WHERE concept_id=:c"),dict(c=concept)):
            continue
        if len(pair) != 2 or any(conn.scalar(text("""
            SELECT max(revision) FROM revisions WHERE document_id=:doc
        """), dict(doc=p["document_id"])) != p["revision"] for p in pair):
            raise ValueError("unpaired_revisions")
        track(conn, sorted(pair,key=lambda p:p["language"]), dict(origin="reference"), False)
        count += 1
    return count


def upgrade(db, root, batch, *, semantic=False, apply=False):
    job, _ = snapshot(db,root,batch)
    with db.connect() as conn:
        rows = conn.execute(text("""
            SELECT p.evidence, en.payload AS en, vi.payload AS vi, b.run_id
            FROM puzzle_evidence p JOIN revisions en ON en.document_id=p.en_doc AND en.revision=2
            JOIN revisions vi ON vi.document_id=p.vi_doc AND vi.revision=2
            JOIN batch_items b ON b.document_id=p.en_doc AND b.revision=2
            WHERE p.batch_id=:batch ORDER BY (p.evidence->>'row')::int LIMIT 501
        """),dict(batch=batch)).all()
    if not 1 <= len(rows) <= 500:
        raise ValueError("expected_small_evaluation_batch")
    baseline = evaluate(db, root, batch, semantic=semantic)
    proposed, report = [], []
    for row, old in zip(rows, baseline, strict=True):
        pair, theme, origin = build([row.en,row.vi],row.evidence)
        if old["puzzle"] != row.evidence["meta"]["id"]:
            raise ValueError("snapshot_changed")
        for item in pair:
            if len(list(chunks(Lesson.model_validate(item)))) != 1:
                raise ValueError("excerpt_limit")
        proposed.append(pair)
        report.append(dict(puzzle=old["puzzle"],theme=theme,origin=origin,
                           en_chars=len(pair[0]["text"]),vi_chars=len(pair[1]["text"]),
                           old_en_vi=old.get("en_vi_rank"),old_vi_en=old.get("vi_en_rank"),
                           alternatives=bool(old["top_differences"] or old["immediate_mates"]>1)))
    if semantic:
        measure_pairs(Encoder(model_root=Path(os.environ["SK_MODEL_ROOT"])),proposed,report)
    for pair, row, signals in zip(proposed,rows,report):
        flagged = not semantic or any((signals.get(k) or 1)>1 for k in
                                     ("old_en_vi","old_vi_en","en_vi_rank","vi_en_rank"))
        signals["priority"] = flagged or signals["alternatives"] or signals["origin"]=="general"
        if not apply:
            continue
        with db.begin() as conn:
            conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
            source = job["source_id"]
            policy = collection.permitted(conn,source)
            review.require_rights(conn,source)
            if semantic and not conn.scalar(text("""
                SELECT permitted_uses @> '{"embedding": true}' FROM eligible_sources WHERE source_id=:s
            """),dict(s=source)):
                raise ValueError("missing_embedding_rights")
            if conn.scalar(text("SELECT 1 FROM teaching_cases WHERE concept_id=:c"),
                           dict(c=pair[0]["concept_id"])):
                signals["result"]="existing"
                continue
            if any(not conn.scalar(text("""
                SELECT 1 FROM revisions r WHERE document_id=:doc AND revision=2
                AND source_id=:source AND status='validated' AND NOT EXISTS
                (SELECT 1 FROM revisions WHERE document_id=:doc AND revision>2)
            """),dict(doc=p["document_id"],source=source)) for p in pair):
                signals["result"]="skipped"
                continue
            write_pair(conn,policy,pair,row.run_id,row.evidence["row"],"coach-1")
            track(conn,pair,signals,signals["priority"])
            signals["result"]="created"
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch")
    parser.add_argument("--semantic",action="store_true")
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--reference",action="store_true")
    args = parser.parse_args()
    db = create_engine(database_url())
    try:
        if args.reference:
            if not args.apply or args.semantic:
                parser.error("Use --reference --apply for a validated reference batch")
            with db.begin() as conn:
                print(enroll_batch(conn,args.batch))
        else:
            report = upgrade(db,Path(os.environ["SK_DATA_ROOT"]),args.batch,
                             semantic=args.semantic,apply=args.apply)
            writer = csv.DictWriter(sys.stdout,fieldnames=report[0],lineterminator="\n")
            writer.writeheader()
            writer.writerows(report)
    finally:
        db.dispose()
