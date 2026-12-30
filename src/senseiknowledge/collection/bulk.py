"""Anonymous standard games. Read only committed partitions of the requested release."""
from hashlib import file_digest
from pathlib import Path
from typing import Literal

import chess
import duckdb
from pydantic import Field
from sqlalchemy import text

from senseiknowledge.contracts import Contract
from senseiknowledge.ingest import digest
from .connectors import safe_path


class Game(Contract):
    kind: Literal["game"]
    moves_uci: list[str] = Field(min_length=1, max_length=1024)
    result: Literal["1-0", "0-1", "1/2-1/2", "*"]


def game_row(item):
    game = Game.model_validate(item)
    board = chess.Board()
    for move in game.moves_uci:
        if len(move) not in (4, 5) or move == "0000" or board.is_game_over():
            raise ValueError("illegal_move")
        try:
            board.push_uci(move)
        except ValueError:
            raise ValueError("illegal_move") from None
    if board.is_game_over() and board.result() != game.result:
        raise ValueError("inconsistent_result")
    sequence = " ".join(game.moves_uci)
    return digest(f"{sequence}|{game.result}".encode()), sequence, game.result, len(game.moves_uci)


def checksum(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def storage(root, source, *parts):
    return safe_path(root, "sk05", digest(source.encode())[:32], *parts)


def part_path(root, job, first):
    return storage(root, job["source_id"], job["run_id"], f"{first:012d}.parquet")


def write_part(conn, root, job, first, games):
    # Only the PostgreSQL manifest makes a file visible. A failed transaction
    # may leave a file, but retry writes the same part before advancing.
    if not games:
        return 0
    candidates = {row[0]: row for row in games}
    accepted = set(conn.scalars(text("""
        INSERT INTO game_keys(source_id,digest,batch_id)
        SELECT :source,d,:batch FROM unnest(CAST(:keys AS text[])) AS d
        ON CONFLICT DO NOTHING RETURNING digest
    """), dict(source=job["source_id"], batch=job["batch_id"], keys=list(candidates))))
    if not accepted:
        return 0
    target = part_path(root, job, first)
    temp = storage(root, job["source_id"], job["run_id"], f"{first:012d}.tmp")
    try:
        with duckdb.connect(config={"threads": "2"}) as db:
            db.execute("""CREATE TABLE games (
                source_id VARCHAR, batch_id VARCHAR, release_id VARCHAR, run_id VARCHAR, row_no BIGINT,
                game_digest VARCHAR, moves_uci VARCHAR, result VARCHAR, plies INTEGER)""")
            prefix = (job["source_id"], job["batch_id"], job["release_id"], job["run_id"])
            rows = [prefix + (row_no, key, moves, result, plies)
                    for key, moves, result, plies, row_no in candidates.values() if key in accepted]
            db.executemany("INSERT INTO games VALUES (?,?,?,?,?,?,?,?,?)", rows)
            db.execute("COPY games TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [str(temp)])
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)
    conn.execute(text("INSERT INTO game_parts VALUES (:batch,:first,:count,:digest)"),
                 dict(batch=job["batch_id"], first=first, count=len(accepted), digest=checksum(target)))
    return len(accepted)


def stats(conn, root: Path, batch):
    job = conn.execute(text("""
        SELECT c.* FROM collections c JOIN sources s USING(source_id)
        JOIN imports i ON i.run_id=c.run_id
        WHERE c.batch_id=:batch AND i.stage='complete' AND s.revoked_at IS NULL
        AND (s.expires_at IS NULL OR s.expires_at>clock_timestamp())
        AND s.permitted_uses @> '{"storage": true}' FOR SHARE OF s
    """), dict(batch=batch)).mappings().one_or_none()
    if not job:
        raise ValueError("bulk_release_unavailable")
    parts = conn.execute(text("""
        SELECT first_row,game_count,digest FROM game_parts WHERE batch_id=:batch ORDER BY first_row
    """), dict(batch=batch)).all()
    result = dict(batch_id=batch, release_id=job["release_id"], source_id=job["source_id"],
                  games=0, results={})
    # Limit open files and the size of DuckDB's input list even for very large jobs.
    with duckdb.connect(config={"threads": "2"}) as db:
        for pos in range(0, len(parts), 128):
            paths = []
            for part in parts[pos:pos+128]:
                path = part_path(root, job, part.first_row)
                if checksum(path) != part.digest:
                    raise ValueError("changed_partition")
                paths.append(str(path))
            rows = db.execute("""
                SELECT result,count(*) FROM read_parquet(?,hive_partitioning=false)
                WHERE release_id=? AND source_id=? AND batch_id=? GROUP BY result
            """, [paths, job["release_id"], job["source_id"], batch]).fetchall()
            for outcome, count in rows:
                result["games"] += count
                result["results"][outcome] = result["results"].get(outcome, 0) + count
    if result["games"] != sum(part.game_count for part in parts):
        raise ValueError("incomplete_partition")
    return result
