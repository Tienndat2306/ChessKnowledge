"""Export reviewer signals from one read-only transaction. Run with the admin image."""
import csv
import sys

from sqlalchemy import create_engine, text

from senseiknowledge.review.advice import screen
from senseiknowledge.settings import database_url


def rows(conn):
    queue = conn.execute(text("""
        SELECT q.* FROM teaching_queue q JOIN eligible_sources s USING(source_id)
        ORDER BY q.priority DESC, q.concept_id
    """)).mappings()
    for q in queue:
        result = screen(conn, q) or dict(level="blocked", flags=["notValidated"])
        note = result.get("note") or {}
        engine = result.get("engine") or {}
        ranks = result.get("ranks") or ["", ""]
        yield dict(concept=q["concept_id"], puzzle=q["signals"].get("puzzle", ""),
                   source=q["source_id"], en=q["en_revision"], vi=q["vi_revision"],
                   assessment=q["outcome"], en_status=q["en_status"], vi_status=q["vi_status"],
                   screening=result["level"], signals=" ".join(result["flags"]),
                   engine=engine.get("name",""), moves=engine.get("moves",""),
                   differences=engine.get("differences",""), mates=" ".join(result.get("mates",[])),
                   rank_en_vi=ranks[0], rank_vi_en=ranks[1],
                   note_vi=note.get("vi",""), note_en=note.get("en",""))


def main():
    with create_engine(database_url(), isolation_level="REPEATABLE READ").begin() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='10s'"))
        writer = None
        for row in rows(conn):
            if writer is None:
                writer = csv.DictWriter(sys.stdout, fieldnames=list(row), lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)


if __name__ == "__main__":
    main()
