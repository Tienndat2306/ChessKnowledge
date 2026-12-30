"""Opt-in PostgreSQL-backed collection runner. Never approves or publishes."""
import argparse
import logging
import os
from pathlib import Path
from urllib.parse import urlsplit
import time
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from senseiknowledge import collection
from senseiknowledge.settings import database_url


def event(conn, actor, action, target, reason, result=None):
    conn.execute(text("""
        INSERT INTO review_events(actor,action,target,reason,result)
        VALUES (:actor,:action,:target,:reason,:result)
    """), dict(actor=actor, action=action, target=target, reason=reason, result=result))


def schedule(conn, source, minutes, enabled, immediate, *, once=False):
    if enabled:
        policy = collection.permitted(conn, source)
        if policy.uploaded:
            raise ValueError("one_time_upload")
        if policy.feed and os.getenv("SK_FEED_WEB") != "1":
            raise ValueError("feeds_disabled")
        if policy.remote and minutes * 60 < policy.interval_seconds:
            raise ValueError("interval_too_short")
    conn.execute(text("""
        INSERT INTO collection_schedules(source_id,every_minutes,enabled,next_at,once_only)
        VALUES (:source,:minutes,:enabled,now()+make_interval(mins=>:delay),:once)
        ON CONFLICT(source_id) DO UPDATE SET every_minutes=excluded.every_minutes,
            enabled=excluded.enabled,next_at=excluded.next_at,once_only=excluded.once_only
    """), dict(source=source, minutes=minutes, enabled=enabled, once=once, delay=0 if immediate else minutes))


def tick(engine, root):
    # Keep just the schedule row locked. The SK-05 worker commits its own pages.
    # A crash releases the lock and preserves the same due time and retry identity.
    with engine.begin() as conn:
        row = conn.execute(text("""
            SELECT source_id,next_at,once_only,last_batch,last_result FROM collection_schedules WHERE enabled AND next_at<=now()
            ORDER BY next_at,source_id LIMIT 1 FOR UPDATE SKIP LOCKED
        """)).first()
        if not row:
            return False
        source = row.source_id
        batch = conn.scalar(text("""
            SELECT batch_id FROM collections WHERE source_id=:s AND finished_at IS NULL
        """), dict(s=source)) or "job-" + uuid5(NAMESPACE_URL, source + "/" + row.next_at.isoformat()).hex
        stop = False
        policy = None
        try:
            with engine.connect() as check:
                policy = collection.permitted(check, source)
            if row.last_result == "validating" and row.last_batch:
                batch = row.last_batch
            job = collection.collect(engine, root, source, batch, max_parts=10,
                                     rows=250 if policy.feed else 1000)
            batch, outcome = job["batch_id"], job["stage"]
            if policy.feed and outcome == "complete":
                from .intake import validate_import
                if not validate_import(engine, batch, policy, limit=5):
                    outcome = "validating"
                elif batch == row.last_batch and row.last_result not in ("collecting","validating","host_wait"):
                    outcome = "unchanged"
        except (ValueError, OSError, SQLAlchemyError, RecursionError, TypeError) as exc:
            # Do not store exception text, remote payloads or local paths.
            if isinstance(exc, ValueError) and str(exc) in (
                "collection_not_authorized", "web_collector_disabled", "request_interval",
                "download_failed", "snapshot_changed", "missing_or_oversize_file", "unexpected_response",
                "invalid_archive", "invalid_puzzle", "host_wait", "rate_limited", "acquisition_limit",
                "expected_one_article", "public_https_only", "processing_limit", "file_too_large"
            ):
                outcome = str(exc)
            else:
                outcome = "collection_failed"
            stop = outcome in ("collection_not_authorized", "snapshot_changed","public_https_only")
            if outcome == "rate_limited" and policy:
                conn.execute(text("""
                    UPDATE collection_hosts SET next_request=clock_timestamp()+interval '15 minutes'
                    WHERE hostname=:host
                """), dict(host=urlsplit(policy.locator).hostname))
            if outcome in ("host_wait","request_interval"):
                batch = row.last_batch
        if row.once_only and outcome not in ("collecting","validating","host_wait"):
            stop = True
        conn.execute(text("""
            UPDATE collection_schedules SET last_at=clock_timestamp(),last_batch=:b,last_result=:result,
                enabled=NOT :stop, next_at=clock_timestamp()+CASE WHEN :result IN ('collecting','validating','host_wait')
                    THEN interval '10 seconds' ELSE make_interval(mins=>every_minutes) END
            WHERE source_id=:s
        """), dict(b=batch, result=outcome, stop=stop, s=source))
        event(conn, "scheduler", "collect", source, outcome, batch)
        return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    root = Path(os.environ["SK_DATA_ROOT"])
    engine = create_engine(database_url(), pool_pre_ping=True)
    try:
        while True:
            try:
                worked = tick(engine, root)
            except SQLAlchemyError:
                if args.once:
                    raise
                logging.error("Scheduler database unavailable")
                worked = False
            if args.once:
                break
            if not worked:
                time.sleep(10)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
