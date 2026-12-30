import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from senseiknowledge.api import create_app
from senseiknowledge import review
from senseiknowledge.ingest import ingest, read_file
from senseiknowledge.settings import database_url
from senseiknowledge.validation import parse_pgn, replay


def collection_command(engine, args):
    from senseiknowledge import collection
    from senseiknowledge.collection.bulk import stats
    from senseiknowledge.collection.connectors import policy_file

    root = os.getenv("SK_DATA_ROOT")
    if args.command in ("collect", "game-stats", "retire") and not root:
        raise ValueError("Set SK_DATA_ROOT to the external data directory")
    if args.command == "collect":
        return collection.collect(engine, Path(root), args.source, args.batch,
                                  rows=args.rows, max_parts=args.max_parts, unseen=args.unseen)
    with engine.begin() as conn:
        if args.command == "register-source":
            return collection.register(conn, policy_file(args.file))
        if args.command == "collection-status":
            return collection.status(conn, args.batch, args.after)
        if args.command == "game-stats":
            return stats(conn, Path(root), args.batch)
        if args.command == "retire":
            return collection.retire(conn, Path(root), args.source)
        review.revoke(conn, args.source)
        managed = conn.scalar(text("SELECT 1 FROM collections WHERE source_id=:s LIMIT 1"),
                              dict(s=args.source))
    if managed:
        if not root:
            raise ValueError("Source revoked. Set SK_DATA_ROOT and run retire to remove managed files")
        with engine.connect() as conn:
            collection.retire(conn, Path(root), args.source)
    return args.source


def interactive_review(engine, batch):
    with engine.connect() as conn:
        rows = review.batch_rows(conn, batch)
    pending = [r for r in rows if r["status"] == "validated"]
    if not pending:
        raise ValueError("No validated lessons. Check status and source rights.")
    reviewer = input("Reviewer name: ").strip()
    if not reviewer:
        raise ValueError("Reviewer required")
    for row in pending:
        with engine.connect() as conn:
            row["review_hints"] = review.review_hints(conn, row)
        print(json.dumps(row, ensure_ascii=False, indent=2, default=str))
        choice = input("Check facts, intents, aliases, translation, attribution and rights [approve/quarantine/skip]: ").strip()
        if choice == "skip":
            continue
        if choice not in ("approve", "quarantine"):
            raise ValueError("Unknown review decision")
        reason = input("Decision reason: ").strip()
        with engine.begin() as conn:
            review.decide(conn, row["document_id"], row["revision"], reviewer,
                          "approved" if choice == "approve" else "quarantined", reason)
        print(f"Recorded {choice} for {row['document_id']} r{row['revision']}")


def execute(conn, args):
    cmd = args.command
    if cmd == "ingest":
        return ingest(conn, args.directory)
    if cmd == "grant":
        return review.grant(conn, args.source, args.evidence, args.expires)
    if cmd == "withdraw":
        return review.withdraw(conn, args.document, args.revision, args.reason)
    if cmd == "rollback":
        return review.activate(conn, args.release)
    if cmd == "releases":
        return [dict(r) for r in conn.execute(text("""
            SELECT release_id, active, published_at, manifest, search_config
            FROM releases ORDER BY published_at DESC
        """)).mappings()]
    return {"status": review.batch_rows, "validate": review.validate,
            "publish": review.publish}[cmd](conn, args.batch)


def main():
    parser = argparse.ArgumentParser(description="SenseiKnowledge maintenance")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("openapi")
    commands.add_parser("releases")
    commands.add_parser("ingest").add_argument("directory", type=Path)
    for name in ("validate", "status", "review", "publish"):
        commands.add_parser(name).add_argument("--batch", required=True)
    grant = commands.add_parser("grant", help="Record verified permission to display excerpts")
    grant.add_argument("source")
    grant.add_argument("--evidence", required=True)
    grant.add_argument("--expires")
    commands.add_parser("revoke").add_argument("source")
    commands.add_parser("retire").add_argument("source")
    commands.add_parser("register-source").add_argument("file", type=Path)
    collect = commands.add_parser("collect")
    collect.add_argument("source")
    collect.add_argument("--batch", required=True)
    collect.add_argument("--rows", type=int, default=1000)
    collect.add_argument("--max-parts", type=int)
    collect.add_argument("--unseen", action="store_true", help="Lichess archive only. Skip known puzzle IDs.")
    status = commands.add_parser("collection-status")
    status.add_argument("--batch", required=True)
    status.add_argument("--after", type=int, default=0)
    commands.add_parser("game-stats").add_argument("--batch", required=True)
    commands.add_parser("rollback").add_argument("release")
    withdraw = commands.add_parser("withdraw")
    withdraw.add_argument("document")
    withdraw.add_argument("revision", type=int)
    withdraw.add_argument("--reason", required=True)
    pgn = commands.add_parser("validate-pgn")
    pgn.add_argument("file", type=Path)
    pgn.add_argument("--claim", default="legal")
    args = parser.parse_args()
    load_dotenv(Path(".env"))
    try:
        if args.command == "openapi":
            spec = json.dumps(create_app().openapi(), ensure_ascii=False, indent=2, sort_keys=True)
            Path("contracts/v1/openapi.json").write_text(spec + "\n", encoding="utf-8", newline="\n")
            return
        if args.command == "validate-pgn":
            line = parse_pgn(read_file(args.file).decode("utf-8-sig"), args.claim)
            result = line.model_dump() | replay(line)
        else:
            engine = create_engine(database_url())
            try:
                if args.command == "review":
                    return interactive_review(engine, args.batch)
                if args.command in {"register-source", "collect", "collection-status", "game-stats",
                                    "retire", "revoke"}:
                    result = collection_command(engine, args)
                else:
                    with engine.begin() as conn:
                        result = execute(conn, args)
            finally:
                engine.dispose()
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    except SQLAlchemyError as exc:
        parser.error(f"Database operation failed ({type(exc).__name__}). Check migrations and input.")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
