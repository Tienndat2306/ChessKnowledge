import argparse
import json
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from senseiknowledge.api import create_app
from senseiknowledge import review
from senseiknowledge.ingest import ingest, read_file
from senseiknowledge.settings import database_url
from senseiknowledge.validation import parse_pgn, replay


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
        choice = input("Check facts, translation, attribution and rights [approve/quarantine/skip]: ").strip()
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
    if cmd == "revoke":
        return review.revoke(conn, args.source)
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
