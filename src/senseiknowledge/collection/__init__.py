"""Approved input snapshots, durable row checkpoints and source retirement."""
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy import text

from senseiknowledge.ingest import LIMIT, Manifest, clean, digest, parse, read_file, store
from .bulk import checksum, game_row, storage, write_part
from .connectors import Policy, acquire, extract_document

PARSER = "collect-1"
USES = ("storage", "display", "embedding", "cloud", "training")


def register(conn, policy: Policy):
    params = policy.model_dump()
    params["uses"] = json.dumps({k: params[k] for k in USES})
    omit = set() if policy.normalize else {"normalize", "infer_metadata"}
    if not policy.feed:
        omit.add("feed")
    params["policy"] = policy.model_dump_json(exclude=omit)
    conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
    conn.execute(text("""
        INSERT INTO sources(source_id,locator,owner_name,attribution,permission_evidence,permitted_uses,expires_at)
        SELECT :source_id,:locator,:owner,:attribution,
            CASE WHEN :display THEN :evidence END, CAST(:uses AS jsonb),CAST(:expires AS timestamptz)
        WHERE CAST(:expires AS timestamptz) IS NULL OR CAST(:expires AS timestamptz)>now()
        ON CONFLICT DO NOTHING
    """), params)
    if not conn.scalar(text("""
        SELECT true FROM sources WHERE source_id=:source_id AND locator=:locator AND owner_name=:owner
          AND attribution=:attribution AND revoked_at IS NULL
          AND (expires_at IS NULL OR expires_at>now())
          AND expires_at IS NOT DISTINCT FROM CAST(:expires AS timestamptz)
          AND permitted_uses=CAST(:uses AS jsonb) AND
          (permission_evidence IS NULL OR permission_evidence=:evidence)
    """), params):
        raise ValueError("source_conflict_or_expired")
    conn.execute(text("""
        INSERT INTO collectors(source_id,policy) VALUES (:source_id,CAST(:policy AS jsonb))
        ON CONFLICT DO NOTHING
    """), params)
    if not conn.scalar(text("""
        SELECT true FROM collectors WHERE source_id=:source_id AND policy=CAST(:policy AS jsonb)
    """), params):
        raise ValueError("policy_conflict")
    return policy.source_id


def permitted(conn, source):
    policy = conn.scalar(text("""
        SELECT policy FROM collectors JOIN sources s USING(source_id)
        WHERE source_id=:source AND revoked_at IS NULL
          AND (expires_at IS NULL OR expires_at>clock_timestamp())
          AND permitted_uses @> '{"storage": true}' FOR SHARE OF s
    """), dict(source=source))
    if not policy:
        raise ValueError("collection_not_authorized")
    return Policy.model_validate(policy)


def job_info(conn, batch, *, lock=False):
    sql = """SELECT c.*,i.stage,i.counts,i.checkpoint,i.raw_digest,i.parser_revision,i.acquired_at
             FROM collections c JOIN imports i USING(run_id) WHERE c.batch_id=:batch"""
    row = conn.execute(text(sql + (" FOR UPDATE OF i" if lock else "")),
                       dict(batch=batch)).mappings().one_or_none()
    return dict(row) if row else None


def status(conn, batch, after=0):
    job = job_info(conn, batch)
    if not job:
        raise ValueError("unknown_collection")
    job["rejects"] = [dict(r) for r in conn.execute(text("""
        SELECT row_no, reason FROM collection_rejects WHERE batch_id=:batch AND row_no>:after
        ORDER BY row_no LIMIT 100
    """), dict(batch=batch, after=after)).mappings()]
    return job


def retire(conn, root, source):
    """Retryable removal after the rights change has already committed."""
    if not conn.scalar(text("""
        SELECT 1 FROM sources WHERE source_id=:source AND revoked_at IS NOT NULL
    """), dict(source=source)):
        raise ValueError("revocation_required")
    count = 0
    for run in conn.scalars(text("SELECT run_id FROM collections WHERE source_id=:source"),
                            dict(source=source)):
        directory = storage(root, source, run)
        if not directory.exists():
            continue
        for path in directory.iterdir():
            if re.fullmatch(r"original|prepared|[0-9]{12,}\.(?:parquet|tmp)", path.name):
                safe_path = storage(root, source, run, path.name)
                safe_path.unlink(missing_ok=True)
                count += 1
    return dict(source_id=source, removed=count)


def start(engine, root, source, batch, *, unseen=False):
    if not re.fullmatch("[a-z0-9][a-z0-9._-]{0,127}", batch):
        raise ValueError("invalid_batch")
    with engine.begin() as conn:
        policy = permitted(conn, source)
        if unseen and (not policy.feed or policy.feed.kind != "lichess_archive"):
            raise ValueError("archive_required")
        current = job_info(conn, batch)
        if current:
            if current["source_id"] != source or current["parser_revision"] != PARSER:
                raise ValueError("batch_conflict")
            return batch
        if conn.scalar(text("SELECT 1 FROM collections WHERE source_id=:s AND finished_at IS NULL"),
                       dict(s=source)):
            raise ValueError("resume_pending_batch_first")
        if policy.remote:
            if os.getenv("SK_FEED_WEB" if policy.feed else "SK_ALLOW_WEB") != "1":
                raise ValueError("web_collector_disabled")
            if policy.feed and not conn.scalar(text("""
                INSERT INTO collection_hosts(hostname,next_request)
                VALUES (:host,clock_timestamp()+interval '10 seconds')
                ON CONFLICT(hostname) DO UPDATE SET next_request=excluded.next_request
                WHERE collection_hosts.next_request<=clock_timestamp() RETURNING hostname
            """), dict(host=urlsplit(policy.locator).hostname)):
                raise ValueError("host_wait")
            # Commit this reservation even when the subsequent request fails.
            if not conn.scalar(text("""
                UPDATE collectors SET next_request=clock_timestamp()+make_interval(secs=>:seconds)
                WHERE source_id=:source AND (next_request IS NULL OR next_request<=clock_timestamp())
                RETURNING source_id
            """), dict(source=source, seconds=policy.interval_seconds)):
                raise ValueError("request_interval")
    base = storage(root, source)
    base.mkdir(parents=True, exist_ok=True)
    temp = storage(root, source, uuid4().hex + ".tmp")
    prepared = temp.with_suffix(".prepared") if policy.feed and policy.normalize else None
    try:
        known = None
        if unseen:
            with engine.connect() as conn:
                known = set(conn.scalars(text("""
                    SELECT DISTINCT concept_id FROM documents
                    WHERE concept_id LIKE 'lichess.puzzle.%' LIMIT 500001
                """)))
                if len(known) > 500000:
                    raise ValueError("acquisition_limit")
        sha, size = acquire(policy, root, temp, known=known)
        prepared_sha = None
        if prepared:
            from .feeds import prepare
            prepare(temp, policy, prepared)
            prepared_sha = checksum(prepared)
        with engine.begin() as conn:
            return attach_snapshot(conn, root, source, batch, temp, sha, size,
                                   prepared=prepared, prepared_sha=prepared_sha)
    finally:
        temp.unlink(missing_ok=True)
        if prepared:
            prepared.unlink(missing_ok=True)


def attach_snapshot(conn, root, source, batch, temp, sha, size, *, prepared=None, prepared_sha=None):
    """Commit the acquired file and the first checkpoint in the caller's transaction."""
    run = digest(f"{source}:{sha}:{PARSER}".encode())
    params = dict(run=run, source=source, sha=sha, size=size, parser=PARSER,
          batch=batch, release="games-" + uuid4().hex)
    conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
    policy = permitted(conn, source)
    if policy.normalize != bool(prepared):
        raise ValueError("snapshot_changed")
    if conn.scalar(text("SELECT 1 FROM batch_items WHERE batch_id=:batch"), params):
        raise ValueError("batch_conflict")
    existing = conn.scalar(text("SELECT batch_id FROM collections WHERE run_id=:run"), params)
    if existing:
        return existing
    if conn.scalar(text("""
        SELECT 1 FROM collections WHERE batch_id=:batch OR (source_id=:source AND finished_at IS NULL)
    """), params):
        raise ValueError("batch_conflict")
    target = storage(root, source, run, "original")
    target.parent.mkdir(exist_ok=True)
    checkpoint = dict(offset=0, row=0)
    if prepared:
        checkpoint.update(prepared_sha=prepared_sha, original_bytes=size,
                          processor="sk064-1" if policy.feed else "sk063-1")
        params["size"] = prepared.stat().st_size
        prepared.replace(storage(root, source, run, "prepared"))
    params["checkpoint"] = json.dumps(checkpoint)
    temp.replace(target)
    conn.execute(text("""
        INSERT INTO imports(run_id,source_id,raw_digest,parser_revision,stage,counts,checkpoint)
        VALUES (:run,:source,:sha,:parser,'collecting',
          '{"games": 0,"lessons": 0,"duplicates": 0,"rejected": 0}', CAST(:checkpoint AS jsonb))
    """), params)
    conn.execute(text("""
        INSERT INTO collections(batch_id,run_id,source_id,size_bytes,release_id)
        VALUES (:batch,:run,:source,:size,:release)
    """), params)
    return batch


def lines(stream, limit):
    for _ in range(limit):
        raw = stream.readline(LIMIT+1)
        if not raw:
            return
        if len(raw) > LIMIT:
            while raw and not raw.endswith(b"\n"):
                raw = stream.readline(LIMIT+1)
            yield None
        else:
            yield raw


def document(conn, policy, path):
    meta = policy.profile
    if policy.format == "json" or (policy.format == "md" and not meta):
        return parse(read_file(path), "input." + policy.format).model_dump()
    doc = f"{meta.concept_id}.{meta.language}"
    rev = conn.scalar(text("SELECT coalesce(max(revision),0)+1 FROM revisions WHERE document_id=:doc"),
                      dict(doc=doc))
    return dict(meta.model_dump(), source_id=policy.source_id, document_id=doc, revision=rev,
                text=extract_document(path, policy))


def lesson_row(conn, policy, job, item, row_no):
    if not isinstance(item, dict) or not isinstance(item.get("document_id"), str):
        raise ValueError("invalid_lesson")
    batch = job["batch_id"]
    if conn.scalar(text("SELECT 1 FROM batch_items WHERE batch_id=:b AND document_id=:d"),
                   dict(b=batch, d=item["document_id"])):
        raise ValueError("duplicate_document")
    filename = f"row-{row_no}.json"
    if policy.feed and policy.normalize:
        previous = conn.execute(text("""
            SELECT revision,payload,source_id FROM revisions WHERE document_id=:doc
            ORDER BY revision DESC LIMIT 1
        """), {"doc":item["document_id"]}).first()
        if previous:
            if previous.source_id != policy.source_id or not previous.payload:
                raise ValueError("duplicate_document")
            if (policy.feed.kind.startswith("lichess_") and item.get("revision") == 1
                    and previous.revision > 1):
                # Re-fetching a base prompt must never supersede an edited or enriched lesson.
                if previous.payload["example"] != item["example"]:
                    raise ValueError("changed_puzzle")
                return False
            item.update(revision=previous.revision + 1, topic=previous.payload["topic"],
                        difficulty=previous.payload["difficulty"])
            current = parse(json.dumps(item).encode(), filename).model_dump(exclude={"revision"})
            prior = parse(json.dumps(previous.payload).encode(), filename).model_dump(exclude={"revision"})
            if prior == current:
                return False
    manifest = Manifest(source_id=policy.source_id, batch_id=batch, locator=policy.locator,
                        owner=policy.owner, attribution=policy.attribution, storage=True, files=[filename])
    with conn.begin_nested():
        locator = f"{policy.locator}#run={job['run_id']}&row={row_no}"
        doc, rev = store(conn, manifest, filename, json.dumps(item, ensure_ascii=False).encode(), locator=locator)
        conn.execute(text("INSERT INTO batch_items VALUES (:b,:name,:run,:doc,:rev)"),
                     dict(b=batch, name=filename, run=job["run_id"], doc=doc, rev=rev))
    return True


def rejection(exc):
    if isinstance(exc, UnicodeError):
        return "invalid_utf8"
    if isinstance(exc, json.JSONDecodeError):
        return "invalid_json"
    if isinstance(exc, ValidationError):
        return "invalid_schema"
    return str(exc) if re.fullmatch("[a-z_]{1,64}", str(exc)) else "invalid_row"


def process(conn, root, job, policy, stream, limit):
    checkpoint, counts = job["checkpoint"], job["counts"]
    stream.seek(checkpoint["offset"])
    row_no = checkpoint["row"]
    games, rejects = [], []
    dataset = policy.format == "jsonl" or policy.normalize
    for raw in lines(stream, limit) if dataset else (b"",):
        row_no += 1
        try:
            if raw is None:
                raise ValueError("row_too_large")
            if dataset:
                item = clean(json.loads(raw.decode("utf-8-sig")))
                if policy.normalize and "_reject" in item:
                    raise ValueError(item["_reject"])
            else:
                item = document(conn, policy, Path(stream.name))
            if isinstance(item, dict) and item.get("kind") == "game":
                games.append((*game_row(item), row_no))
            else:
                inserted = lesson_row(conn, policy, job, item, row_no)
                counts["lessons" if inserted else "duplicates"] += 1
        except (ValueError, TypeError, RecursionError) as exc:
            rejects.append(dict(batch=job["batch_id"], row=row_no, reason=rejection(exc)))
    if rejects:
        conn.execute(text("INSERT INTO collection_rejects VALUES (:batch,:row,:reason)"), rejects)
    added = write_part(conn, root, job, checkpoint["row"]+1, games)
    counts["games"] += added
    counts["duplicates"] += len(games)-added
    counts["rejected"] += len(rejects)
    offset = stream.tell() if dataset else job["size_bytes"]
    if row_no == checkpoint["row"] or offset > job["size_bytes"]:
        raise ValueError("snapshot_changed")
    done = offset == job["size_bytes"]
    conn.execute(text("""
        UPDATE imports SET stage=:stage,counts=CAST(:counts AS jsonb),checkpoint=checkpoint || CAST(:checkpoint AS jsonb)
        WHERE run_id=:run
    """), dict(stage="complete" if done else "collecting", run=job["run_id"],
               counts=json.dumps(counts), checkpoint=json.dumps(dict(row=row_no, offset=offset))))
    if done:
        conn.execute(text("UPDATE collections SET finished_at=now() WHERE batch_id=:batch"),
                     dict(batch=job["batch_id"]))
    return done


def collect(engine, root, source, batch, *, rows=1000, max_parts=None, unseen=False):
    if not 1 <= rows <= 10000 or (max_parts is not None and max_parts < 1):
        raise ValueError("invalid_batch_limits")
    batch = start(engine, root, source, batch, unseen=unseen)
    with engine.connect() as conn:
        job = job_info(conn, batch)
        if job["stage"] == "complete":
            return status(conn, batch)
    path = storage(root, source, job["run_id"], "original")
    if checksum(path) != job["raw_digest"]:
        raise ValueError("snapshot_changed")
    if "prepared_sha" in job["checkpoint"]:
        path = storage(root, source, job["run_id"], "prepared")
        if checksum(path) != job["checkpoint"]["prepared_sha"]:
            raise ValueError("snapshot_changed")
    with path.open("rb") as stream:
        while max_parts is None or max_parts > 0:
            with engine.begin() as conn:
                conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
                policy = permitted(conn, source)
                job = job_info(conn, batch, lock=True)
                if job["stage"] == "complete" or process(conn, root, job, policy, stream, rows):
                    break
            if max_parts is not None:
                max_parts -= 1
    with engine.connect() as conn:
        return status(conn, batch)
