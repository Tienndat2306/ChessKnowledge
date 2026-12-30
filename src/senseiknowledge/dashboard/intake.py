"""Session-bound previews and confirmed imports through the SK-05 collector."""
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import re
from tempfile import TemporaryDirectory
from threading import Lock, Timer
import time
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import Field, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from senseiknowledge import collection, review
from senseiknowledge.collection import bulk, connectors, prepare as processing
from senseiknowledge.contracts import Contract
from senseiknowledge.ingest import ID, LIMIT, Label, clean, parse
from .scheduler import event

TTL = 900
MIB = 1024 ** 2


def error_code(exc):
    if isinstance(exc, (ValidationError, UnicodeError, json.JSONDecodeError)):
        return collection.rejection(exc)
    allowed = {"chess_only", "invalid_filename", "invalid_https_locator", "web_collector_disabled", "expired_permission",
               "source_exists", "duplicate_input", "empty_input", "preview_expired", "request_interval",
               "storage_unavailable", "download_failed", "snapshot_changed", "public_https_only",
               "unsupported_pdf", "invalid_pdf", "invalid_pdf_text", "invalid_document_text",
               "expected_one_article", "unexpected_response", "wrong_source", "inconsistent_document",
               "acquisition_limit", "file_too_large", "use_structured_markdown", "unavailable",
               "missing_json_front_matter", "collection_not_authorized"}
    return str(exc) if str(exc) in allowed | processing.ERRORS else "invalid_input"


class Intake(Contract):
    source_id: ID
    owner: Label
    attribution: Label
    evidence: Label
    storage: bool
    display: bool = False
    expires: Label | None = None
    format: connectors.Format
    normalize: bool = False
    infer_metadata: bool = True
    embedding: bool = False
    filename: Label | None = None
    url: Label | None = None
    web_consent: bool = False
    profile: connectors.Profile | None = None
    interval_seconds: int = Field(default=60, ge=60, le=86400)

    def policy(self):
        if not self.storage or bool(self.url) == bool(self.filename):
            raise ValueError("invalid_input")
        if self.url:
            if not self.url.startswith("https://") or not self.web_consent:
                raise ValueError("invalid_https_locator")
            if os.getenv("SK_ALLOW_WEB") != "1":
                raise ValueError("web_collector_disabled")
        elif Path(self.filename).suffix.lower() != "." + self.format:
            raise ValueError("invalid_filename")
        if self.expires:
            expiry = datetime.fromisoformat(self.expires)
            if expiry.tzinfo is None or expiry <= datetime.now(timezone.utc):
                raise ValueError("expired_permission")
        sizes = {"md": LIMIT if not self.profile else 16*MIB, "json": LIMIT, "jsonl": 128*MIB}
        fields = clean(self.model_dump(exclude={"filename", "url", "web_consent"}))
        if self.format in processing.AUTO:
            fields["normalize"] = True
        if fields["normalize"]:
            sizes.update(pdf=64*MIB, pgn=128*MIB, csv=128*MIB,
                         docx=32*MIB, xlsx=32*MIB, xls=32*MIB)
        return connectors.Policy(**fields, locator=self.url or "upload/" + self.filename,
                                 max_bytes=sizes.get(self.format, 16*MIB))


@dataclass
class Preview:
    owner: str
    policy: connectors.Policy
    directory: TemporaryDirectory
    deadline: float
    sha: str = ""
    prepared_sha: str = ""
    busy: bool = False
    timer: Timer | None = None

    def cleanup(self):
        if self.timer:
            self.timer.cancel()
        self.directory.cleanup()

    @property
    def path(self):
        return Path(self.directory.name) / "original"


def root():
    path = os.getenv("SK_DATA_ROOT")
    if not path:
        raise ValueError("storage_unavailable")
    return Path(path)


def duplicate(conn, sha):
    return bool(conn.scalar(text("SELECT 1 FROM imports WHERE raw_digest=:sha LIMIT 1"), {"sha":sha}))


def check_new_source(conn, policy):
    if conn.scalar(text("""
        SELECT 1 FROM sources WHERE source_id=:s OR (:remote AND locator=:url) LIMIT 1
    """), dict(s=policy.source_id, remote=policy.remote, url=policy.locator)):
        raise ValueError("source_exists")
    if policy.expires and datetime.fromisoformat(policy.expires) <= datetime.now(timezone.utc):
        raise ValueError("expired_permission")


def sample(conn, policy, item):
    if policy.normalize and "_reject" in item:
        raise ValueError(item["_reject"])
    if isinstance(item, dict) and item.get("kind") == "game":
        _, moves, result, length = bulk.game_row(item)
        return dict(kind="game", moves=moves[:500], result=result, plies=length)
    lesson = parse(json.dumps(item, ensure_ascii=False).encode(), "row.json")
    if lesson.source_id != policy.source_id:
        raise ValueError("wrong_source")
    # Never return another source's body. Flag identical text for human review.
    identical = conn.scalar(text("""
        SELECT 1 FROM revisions r JOIN documents d USING(document_id)
        JOIN sources s USING(source_id)
        WHERE d.domain=:domain AND d.language=:language AND r.payload->>'text'=:body
          AND s.revoked_at IS NULL AND (s.expires_at IS NULL OR s.expires_at>now())
          AND s.permitted_uses @> '{"storage": true}' LIMIT 1
    """), dict(domain=lesson.domain, language=lesson.language, body=lesson.text))
    return dict(kind="lesson", title=lesson.title, text=lesson.text[:1800], length=len(lesson.text),
                language=lesson.language, topic=lesson.topic, document_id=lesson.document_id,
                revision=lesson.revision, identical=bool(identical), difficulty=lesson.difficulty,
                aliases=lesson.aliases, intents=lesson.intents)


def inspect_preview(engine, ticket, preview):
    policy, path = preview.policy, preview.path
    size = path.stat().st_size
    if size == 0:
        raise ValueError("empty_input")
    sha = bulk.checksum(path)
    total = None
    if policy.normalize:
        total = processing.convert(path, policy)
        path = path.with_name("prepared")
        preview.prepared_sha = bulk.checksum(path)
    entries = []
    with engine.connect() as conn:
        if policy.normalize or policy.format == "jsonl":
            with path.open("rb") as stream:
                for index, raw in enumerate(collection.lines(stream, 5), 1):
                    try:
                        if raw is None:
                            raise ValueError("row_too_large")
                        entry = sample(conn, policy, clean(json.loads(raw.decode("utf-8-sig"))))
                    except (ValueError, TypeError, RecursionError) as exc:
                        entry = dict(kind="reject", reason=collection.rejection(exc))
                    entries.append(dict(entry, row=index))
        else:
            entries.append(sample(conn, policy, collection.document(conn, policy, path)))
        repeated = duplicate(conn, sha)
    preview.sha = sha
    return dict(ticket=ticket, source_id=policy.source_id, locator=policy.locator, size=size,
                sha=sha, samples=entries, duplicate=repeated, display=policy.display,
                total=total, embedding=policy.embedding)


def commit(engine, item, actor):
    policy = item.policy
    batch = "ui-" + uuid4().hex
    base = bulk.storage(root(), policy.source_id)
    base.mkdir(parents=True, exist_ok=True)
    temporary = bulk.storage(root(), policy.source_id, batch+".tmp")
    converted = bulk.storage(root(), policy.source_id, batch+".prepared") if policy.normalize else None
    try:
        with item.path.open("rb") as src, temporary.open("xb") as out:
            shutil.copyfileobj(src, out)
        if not item.sha or bulk.checksum(temporary) != item.sha:
            raise ValueError("snapshot_changed")
        if converted:
            with item.path.with_name("prepared").open("rb") as src, converted.open("xb") as out:
                shutil.copyfileobj(src, out)
            if bulk.checksum(converted) != item.prepared_sha:
                raise ValueError("snapshot_changed")
        with engine.begin() as conn:
            conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
            if duplicate(conn, item.sha):
                raise ValueError("duplicate_input")
            check_new_source(conn, policy)
            collection.register(conn, policy)
            if policy.remote:
                conn.execute(text("""
                    UPDATE collectors SET next_request=now()+make_interval(secs=>:seconds)
                    WHERE source_id=:s
                """), dict(seconds=policy.interval_seconds, s=policy.source_id))
            collection.attach_snapshot(conn, root(), policy.source_id, batch, temporary,
                                       item.sha, temporary.stat().st_size, prepared=converted,
                                       prepared_sha=item.prepared_sha)
            event(conn, actor, "import", policy.source_id, policy.evidence, batch)
    finally:
        temporary.unlink(missing_ok=True)
        if converted:
            converted.unlink(missing_ok=True)
    return batch


def process(engine, batch):
    with engine.connect() as conn:
        job = collection.job_info(conn, batch)
        if not job or job["stage"] == "retired":
            raise ValueError("unavailable")
        policy = collection.permitted(conn, job["source_id"])
    collection.collect(engine, root(), policy.source_id, batch, rows=250)
    validate_import(engine, batch, policy)


def validate_import(engine, batch, policy, *, limit=None):
    # Keep display permission independent of storage. Bound validation transactions.
    if policy.display:
        while limit is None or limit > 0:
            with engine.begin() as conn:
                conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
                collection.permitted(conn, policy.source_id)
                targets = conn.execute(text("""
                    SELECT document_id,revision FROM batch_items JOIN revisions USING(document_id,revision)
                    WHERE batch_id=:batch AND status='draft' ORDER BY document_id LIMIT 30
                """), dict(batch=batch)).all()
                if not targets:
                    return True
                for doc, revision in targets:
                    review.validate(conn, batch, only=(doc, revision))
            if limit is not None:
                limit -= 1
        return False
    return True


class IntakeService:
    def __init__(self, engine):
        self.engine = engine
        self.guard = Lock()
        self.pending = {}
        self.running = set()
        self.remote_times = {}

    def close(self):
        with self.guard:
            for item in self.pending.values():
                item.cleanup()
            self.pending.clear()

    def sign_out(self, owner):
        with self.guard:
            for ticket, item in list(self.pending.items()):
                if item.owner == owner:
                    item.deadline = 0
                    if not item.busy:
                        self.pending.pop(ticket).cleanup()

    def forget(self, ticket):
        with self.guard:
            item = self.pending.get(ticket)
            if item and not item.busy:
                self.pending.pop(ticket).cleanup()

    def reserve(self, owner, policy):
        with self.guard:
            now = time.monotonic()
            if len(self.pending) >= 8:
                raise HTTPException(429, "preview_limit")
            if policy.remote:
                self.remote_times = {u:d for u,d in self.remote_times.items() if now < d}
                if policy.locator in self.remote_times:
                    raise ValueError("request_interval")
                self.remote_times[policy.locator] = now + policy.interval_seconds
            ticket = uuid4().hex
            item = Preview(owner, policy, TemporaryDirectory(prefix="sk-preview-"), now + TTL,
                           busy=policy.remote)
            self.pending[ticket] = item
            item.timer = Timer(TTL, self.forget, args=(ticket,))
            item.timer.daemon = True
            item.timer.start()
            return ticket, item

    def take(self, ticket, owner, *, remove=False):
        with self.guard:
            item = self.pending.get(ticket)
            if not item or item.owner != owner or item.busy or item.deadline <= time.monotonic():
                raise ValueError("preview_expired")
            if remove:
                self.pending.pop(ticket)
            item.busy = True
            return item

    def finish(self, ticket, item, ok):
        with self.guard:
            item.busy = False
            if not ok or item.deadline <= time.monotonic():
                self.pending.pop(ticket, None)
                item.cleanup()
                if ok:
                    raise ValueError("preview_expired")

    def queue(self, tasks, batch):
        with self.guard:
            if batch in self.running:
                return
            self.running.add(batch)
        tasks.add_task(self.run, batch)

    def run(self, batch):
        try:
            try:
                process(self.engine, batch)
                result = "complete"
            except (OSError, ValueError, SQLAlchemyError):
                result = "collection_failed"
            with self.engine.begin() as conn:
                event(conn, "worker", "process", batch, result)
        finally:
            with self.guard:
                self.running.discard(batch)


def router(service, actor, cookie):
    routes = APIRouter(prefix="/admin/intake")
    engine = service.engine

    @routes.post("/prepare")
    def prepare(data: Intake, request: Request, name=Depends(actor)):
        policy = data.policy()
        with engine.connect() as conn:
            check_new_source(conn, policy)
        ticket, item = service.reserve(request.cookies[cookie], policy)
        if not policy.remote:
            return dict(ticket=ticket, max_bytes=policy.max_bytes)
        ok = False
        try:
            connectors.acquire(policy, root(), item.path)
            result = inspect_preview(engine, ticket, item)
            ok = True
            return result
        except OSError:
            raise ValueError("download_failed") from None
        finally:
            service.finish(ticket, item, ok)

    @routes.post("/{ticket}/upload")
    async def upload(ticket: str, request: Request, name=Depends(actor)):
        item = service.take(ticket, request.cookies[cookie])
        ok = False
        try:
            if item.sha or item.policy.remote:
                raise ValueError("preview_expired")
            with item.path.open("xb") as out:
                async for block in request.stream():
                    if out.tell()+len(block) > item.policy.max_bytes:
                        raise HTTPException(413, "file_too_large")
                    await run_in_threadpool(out.write, block)
            result = await run_in_threadpool(inspect_preview, engine, ticket, item)
            ok = True
            return result
        except OSError:
            raise ValueError("storage_unavailable") from None
        finally:
            service.finish(ticket, item, ok)

    @routes.post("/{ticket}/discard")
    def discard(ticket: str, request: Request, name=Depends(actor)):
        service.take(ticket, request.cookies[cookie], remove=True).cleanup()
        return {"ok": True}

    @routes.post("/{ticket}/commit")
    def confirm(ticket: str, request: Request, tasks: BackgroundTasks, name=Depends(actor)):
        item = service.take(ticket, request.cookies[cookie], remove=True)
        try:
            if not item.sha:
                raise ValueError("preview_expired")
            batch = commit(engine, item, name)
        except OSError:
            raise ValueError("storage_unavailable") from None
        finally:
            item.cleanup()
        service.queue(tasks, batch)
        return dict(batch_id=batch)

    @routes.get("/progress/{batch}")
    def progress(batch: ID, name=Depends(actor)):
        with service.guard:
            running = batch in service.running
        with engine.connect() as conn:
            job = collection.status(conn, batch)
            job["lessons"] = [dict(row) for row in conn.execute(text("""
                SELECT document_id,revision,title,status FROM batch_items
                JOIN revisions USING(document_id,revision) WHERE batch_id=:b
                ORDER BY document_id LIMIT 10
            """), {"b":batch}).mappings()]
            job["outcome"] = conn.scalar(text("""
                SELECT reason FROM review_events WHERE action='process' AND target=:b
                ORDER BY event_id DESC LIMIT 1
            """), {"b":batch})
            job["scheduled"] = batch.startswith("job-")
            if job["scheduled"]:
                scheduled = conn.execute(text("""
                    SELECT enabled,last_result FROM collection_schedules WHERE last_batch=:b
                """), {"b":batch}).first()
                running = bool(scheduled and scheduled.enabled and scheduled.last_result in ("collecting","validating"))
                job["outcome"] = ("validating" if scheduled and scheduled.last_result=="validating"
                                  else job["stage"])
        job["running"] = running
        return job

    @routes.post("/{batch}/resume")
    def resume(batch: ID, tasks: BackgroundTasks, name=Depends(actor)):
        with engine.begin() as conn:
            if not re.fullmatch("ui-[0-9a-f]{32}", batch) or not conn.scalar(text("""
                SELECT 1 FROM review_events WHERE action='import' AND result=:b
            """), {"b":batch}):
                raise ValueError("unavailable")
            job = collection.job_info(conn, batch)
            if not job or job["stage"] == "retired":
                raise ValueError("unavailable")
            collection.permitted(conn, job["source_id"])
            event(conn, name, "resume", batch, "resume")
        service.queue(tasks, batch)
        return {"batch_id":batch}

    return routes
