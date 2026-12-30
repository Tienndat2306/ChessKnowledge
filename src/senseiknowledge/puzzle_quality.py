"""Read-only comparison against the retained archive and the saved engine decisions."""
import argparse
import csv
import json
import os
from pathlib import Path
import sys

import chess
import chess.engine
from sqlalchemy import create_engine, text

from .encoder import Encoder
from .enrichment import snapshot
from .indexing import chunks
from .ingest import Lesson
from .puzzle_engine import engine, facts, record
from .settings import database_url
from .teaching import edition


def inspect_pair(pair, meta, evidence, lessons):
    f = facts(pair[0]["example"])
    if meta != evidence["meta"] or json.loads(json.dumps(f)) != evidence["facts"]:
        raise ValueError("evidence_mismatch")
    analysis = evidence["analysis"]
    if len(analysis) != len(f["events"]):
        raise ValueError("missing_analysis")
    board = chess.Board(pair[0]["example"]["start_fen"])
    differences = 0
    for i, uci in enumerate(pair[0]["example"]["moves_uci"]):
        if i % 2 == 0:
            test = analysis[i//2]
            if test["ply"] != i+1 or test["played"]["move"] != uci:
                raise ValueError("wrong_move")
            differences += int(test["candidates"][0]["move"] != uci)
            for variation in [*test["candidates"], test["played"]]:
                if board.san(board.parse_uci(variation["move"])) != variation["san"]:
                    raise ValueError("wrong_san")
                sample = board.copy()
                for token in variation["pv"].split():
                    if token.endswith("."):
                        continue
                    sample.push_san(token.split("...")[-1])
        board.push_uci(uci)
    for original, lesson in zip(pair, lessons, strict=True):
        expected = edition(original, meta, f, evidence["focus"], analysis) | dict(revision=2)
        if (Lesson.model_validate(expected) != Lesson.model_validate(lesson)
                or len(list(chunks(Lesson.model_validate(lesson)))) != 1):
            raise ValueError("lesson_mismatch")
    return dict(puzzle=meta["id"], rating=meta["rating"], focus=evidence["focus"],
                solver_moves=len(analysis), top_differences=differences, mate=int(f["mate"]),
                immediate_mates=len(f["mates"]), material_delta=f["delta"],
                en_chars=len(lessons[0]["text"]), vi_chars=len(lessons[1]["text"]))


def independent_search(sf, example):
    board = chess.Board(example["start_fen"])
    differences = 0
    for i, uci in enumerate(example["moves_uci"]):
        move = board.parse_uci(uci)
        if i % 2 == 0:
            best = sf.analyse(board, chess.engine.Limit(nodes=450000), game=object())
            if best["pv"][0] != move:
                differences += 1
        board.push(move)
    return differences


def measure_pairs(encoder, pairs, report):
    import numpy as np
    en = np.array([encoder.encode(pair[0]["text"]) for pair in pairs])
    vi = np.array([encoder.encode(pair[1]["text"]) for pair in pairs])
    scores = en @ vi.T
    for i, item in enumerate(report):
        item.update(cosine=round(float(scores[i,i]), 5),
                    en_vi_rank=1+int((scores[i,:]>scores[i,i]).sum()),
                    vi_en_rank=1+int((scores[:,i]>scores[i,i]).sum()))


def evaluate(db, root, batch, *, semantic=False, deep=False):
    job, path = snapshot(db, root, batch)
    with db.connect() as conn:
        if semantic and not conn.scalar(text("""
            SELECT permitted_uses @> '{"embedding": true}' FROM eligible_sources WHERE source_id=:s
        """), dict(s=job["source_id"])):
            raise ValueError("missing_embedding_rights")
        rows = conn.execute(text("""
            SELECT p.evidence,en.payload AS en,vi.payload AS vi
            FROM puzzle_evidence p JOIN revisions en ON en.document_id=p.en_doc AND en.revision=p.revision
            JOIN revisions vi ON vi.document_id=p.vi_doc AND vi.revision=p.revision
            WHERE p.batch_id=:batch AND en.source_id=:source AND vi.source_id=:source
            ORDER BY (p.evidence->>'row')::int
        """), dict(batch=batch, source=job["source_id"])).all()
    if not rows or (semantic and len(rows)>500):
        raise ValueError("expected_small_evaluation_batch")
    report, texts = [], [set(),set()]
    with path.open(encoding="utf8") as stream:
        it = enumerate(stream, 1)
        for evidence, en, vi in rows:
            line = next((line for n,line in it if n == evidence["row"]), None)
            if not line or evidence["parent"] != job["raw_digest"]:
                raise ValueError("snapshot_mismatch")
            pair, meta = record(line, job["source_id"])
            report.append(inspect_pair(pair, meta, evidence, (en,vi)))
            for seen, item in zip(texts, (en, vi)):
                if item["text"] in seen:
                    raise ValueError("duplicate_text")
                seen.add(item["text"])
    if semantic:
        encoder = Encoder(model_root=Path(os.environ["SK_MODEL_ROOT"]))
        measure_pairs(encoder, [(r.en, r.vi) for r in rows], report)
    if deep:
        with engine() as sf:
            for item, row in zip(report, rows):
                item["deep_differences"] = independent_search(sf, row.en["example"])
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch")
    parser.add_argument("--semantic", action="store_true")
    parser.add_argument("--deep", action="store_true")
    args = parser.parse_args()
    db = create_engine(database_url())
    try:
        report = evaluate(db, Path(os.environ["SK_DATA_ROOT"]), args.batch,
                          semantic=args.semantic, deep=args.deep)
        writer = csv.DictWriter(sys.stdout, fieldnames=report[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(report)
    finally:
        db.dispose()
