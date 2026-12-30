"""Read-only SK-06.8 demo inventory. Run inside the admin image with python -."""
import csv
import re
import sys

import chess
from sqlalchemy import create_engine, text

from senseiknowledge.coaching import build
from senseiknowledge.ingest import Lesson
from senseiknowledge.review.publication import check_pair
from senseiknowledge.settings import database_url


def verify_reference(concept, example):
    """Check the tactics asserted by the six specific SK-06.4 reference positions."""
    board = chess.Board(example["start_fen"])
    first = example["moves_uci"][0]
    immediate = chess.Move.from_uci("d1d4") in board.legal_moves
    board.push_uci(first)
    targets = board.attacks(chess.C7)
    checks = {
        "chess.wiki.pin": board.is_pinned(chess.BLACK, chess.E7)
            and not any(board.generate_legal_moves(from_mask=chess.BB_E7)),
        "chess.wiki.fork": board.is_check() and chess.E8 in targets and chess.B5 in targets,
        "chess.wiki.discovery": chess.E1 in board.checkers() and chess.F7 in board.attacks(chess.C4),
        "chess.wiki.skewer": chess.E1 in board.checkers() and board.king(chess.BLACK) == chess.E5
            and board.piece_at(chess.E8) == chess.Piece(chess.QUEEN, chess.BLACK),
        "chess.wiki.smothered": board.is_checkmate() and chess.F7 in board.checkers()
            and all(board.color_at(sq) == chess.BLACK for sq in [chess.G7, chess.G8, chess.H7]),
        "chess.wiki.zwischenzug": immediate and board.is_check() and example["moves_uci"][-1] == "d1d4",
    }
    if concept in checks and not checks[concept]:
        raise ValueError("review_reference_again " + concept)


def inspect(conn, concept):
    pair = check_pair(conn, concept)
    q = conn.execute(text("""
        SELECT outcome,priority FROM teaching_queue WHERE concept_id=:concept
    """), dict(concept=concept)).mappings().one_or_none()
    puzzle = conn.execute(text("""
        SELECT p.evidence, en.payload AS en,vi.payload AS vi FROM puzzle_evidence p
        JOIN revisions en ON en.document_id=p.en_doc AND en.revision=p.revision
        JOIN revisions vi ON vi.document_id=p.vi_doc AND vi.revision=p.revision
        WHERE p.concept_id=:concept
    """), dict(concept=concept)).one_or_none()
    origin = "reference"
    verify_reference(concept, pair[0]["payload"]["example"])
    squares = [set(re.findall(r"[a-h][1-8]", r["payload"]["text"])) for r in pair]
    if puzzle:
        proposed, _, origin = build([puzzle.en, puzzle.vi], puzzle.evidence)
        if any(Lesson.model_validate(p) != Lesson.model_validate(row["payload"])
               for p, row in zip(proposed, pair, strict=True)):
            origin = "edited"
    current = conn.scalar(text("""
        SELECT count(*) FROM release_members m JOIN releases USING(release_id)
        JOIN revisions r USING(document_id,revision)
        WHERE active AND r.status='published' AND
            (document_id,revision) IN ((:en,:a),(:vi,:b))
    """), dict(en=pair[0]["document_id"], vi=pair[1]["document_id"],
               a=pair[0]["revision"], b=pair[1]["revision"]))
    return dict(concept=concept, puzzle=puzzle.evidence["meta"]["id"] if puzzle else "",
                source=pair[0]["source_id"], scope="demo" if pair[0]["permission_evidence"] == "Demo-only" else "local",
                en_revision=pair[0]["revision"], vi_revision=pair[1]["revision"],
                en_status=pair[0]["status"], vi_status=pair[1]["status"],
                assessment=q["outcome"] if q else "untracked", priority=int(q and q["priority"] or 0),
                active_editions=current, origin=origin, plies=len(pair[0]["moves_uci"]),
                same_squares=int(squares[0] == squares[1]),
                en_digest=pair[0]["normalized_digest"], vi_digest=pair[1]["normalized_digest"])


def main():
    with create_engine(database_url(), isolation_level="REPEATABLE READ").begin() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='10s'"))
        concepts = conn.scalars(text("""
            SELECT DISTINCT concept_id FROM documents WHERE domain='chess' ORDER BY concept_id
        """)).all()
        records = [inspect(conn, c) for c in concepts]
        if not records:
            raise ValueError("empty_inventory")
        output = csv.DictWriter(sys.stdout, fieldnames=list(records[0]), lineterminator="\n")
        output.writeheader()
        output.writerows(records)


if __name__ == "__main__":
    main()
