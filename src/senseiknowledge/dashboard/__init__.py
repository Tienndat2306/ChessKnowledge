"""Independent, loopback-only reviewer application. No routes on the v1 read API."""
from contextlib import asynccontextmanager
from hashlib import sha256
import os
from pathlib import Path
import secrets
from threading import Lock
import time
from typing import Literal
from uuid import uuid4

import chess.svg
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from senseiknowledge import collection, review
from senseiknowledge.admin_password import verify_password
from senseiknowledge.contracts import Contract, Example, Lookup
from senseiknowledge.ingest import ID, Label, clean
from senseiknowledge.review import publication, quality
from senseiknowledge.settings import database_url, secret
from . import assist, feeds, library


ADMIN_NAME = "Admin"


class Login(Contract):
    name: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=512, repr=False)


class Edit(Contract):
    title: Label
    text: str = Field(min_length=1, max_length=50000)
    aliases: list[Label] = Field(max_length=32)
    intents: list[str] = Field(max_length=6)
    example: Example | None


class Change(Contract):
    action: Literal["validate", "approve", "quarantine", "withdraw", "edit", "translate", "publish", "publish_pair"]
    peer_revision: int | None = Field(default=None, ge=1, le=2147483647)
    document_id: ID
    revision: int = Field(ge=1, le=2147483647)
    status: str
    reason: str = Field(min_length=1, max_length=500)
    edit: Edit | None = None
    active: str | None = None


class Criteria(Contract):
    accuracy: bool
    reasoning: bool
    transfer: bool
    translation: bool


class Assessment(Contract):
    concept: ID
    en: int = Field(ge=1, le=2147483647)
    vi: int = Field(ge=1, le=2147483647)
    previous: int | None
    checks: Criteria
    approve_pair: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")
    reason: str = Field(min_length=1, max_length=500)


class Publication(Contract):
    active: str | None
    selected: dict[ID, str] = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=500)


class Operation(Contract):
    action: Literal["rollback", "grant", "schedule"]
    target: ID
    reason: str = Field(min_length=1, max_length=500)
    active: str | None = None
    minutes: int = Field(default=1440, ge=1, le=525600)
    enabled: bool = True
    immediate: bool = False
    once: bool = False


class Probe(Contract):
    query: str = Field(min_length=1, max_length=600)
    language: Literal["en", "vi"]
    domain: Literal["chess"]
    address: Literal["em", "con"] = "em"


def protected_change(conn, reason):
    if not reason.strip() or "\0" in reason:
        raise ValueError("missing_reason")
    conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))


def ensure_active(conn, expected):
    if conn.scalar(text("SELECT release_id FROM releases WHERE active")) != expected:
        raise ValueError("stale_release")


def create_app():
    # The scheduler also runs as a standalone module under this package.
    from .scheduler import event, schedule
    from . import intake

    password_hash = os.getenv("SK_ADMIN_PASSWORD_HASH", "")
    for reserved in (secret("SK_DB_PASSWORD"), os.getenv("SK_READ_TOKEN", "")):
        if verify_password(reserved, password_hash):
            raise ValueError("Use a dedicated administrator password")
    engine = create_engine(database_url(), pool_pre_ping=True, pool_timeout=4,
                           connect_args={"options": "-c lock_timeout=4000 -c statement_timeout=15000"})
    sessions = {}
    imports = intake.IntakeService(engine)
    lock = Lock()
    cookie = "sk_review_" + sha256(password_hash.encode()).hexdigest()[:10]
    attempts = []

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            sessions.clear()
            imports.close()
            engine.dispose()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.middleware("http")
    async def private(request: Request, call_next):
        if request.method == "POST":
            upload = request.url.path.startswith("/admin/intake/") and request.url.path.endswith("/upload")
            expected = "application/octet-stream" if upload else "application/json"
            if (request.headers.get("x-sk-admin") != "1"
                    or request.headers.get("content-type", "").split(";")[0] != expected
                    or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"):
                return JSONResponse({"detail": "private"}, 403)
            if not upload:
                body = bytearray()
                async for block in request.stream():
                    if len(body) + len(block) > 262144:
                        return JSONResponse({"detail": "limit"}, 413)
                    body.extend(block)
                request._body = bytes(body)
        response = await call_next(request)
        response.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; object-src 'none'; "
                                       "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"})
        return response

    @app.exception_handler(RequestValidationError)
    async def bad_request(request, exc):
        return JSONResponse({"detail": "invalid_fields"}, 422)

    @app.exception_handler(ValueError)
    async def conflict(request, exc):
        safe = {"assessment_required","example_mismatch","validated_pair_required",
                "stale_revision", "stale_release", "translation_exists", "unchanged", "missing_reason", "unavailable",
                 "unknown_revision", "collection_not_authorized", "interval_too_short", "no_release","feeds_disabled"}
        if request.url.path.startswith("/admin/intake/"):
            return JSONResponse({"detail": intake.error_code(exc)}, 409)
        return JSONResponse({"detail": str(exc) if str(exc) in safe else "conflict"}, 409)

    @app.exception_handler(SQLAlchemyError)
    async def unavailable(request, exc):
        return JSONResponse({"detail": "database"}, 503)

    def actor(request: Request):
        with lock:
            entry = sessions.get(request.cookies.get(cookie))
            if not entry or entry[1] <= time.monotonic():
                raise HTTPException(401, "sign_in")
            return entry[0]

    @app.post("/admin/login")
    def login(data: Login, request: Request, response: Response):
        with lock:
            now = time.monotonic()
            attempts[:] = [t for t in attempts if now-t < 60]
            if len(attempts) >= 12:
                raise HTTPException(429, "slow_down")
            if data.name != ADMIN_NAME or not verify_password(data.password, password_hash):
                attempts.append(now)
                raise HTTPException(401, "login")
            for key, entry in list(sessions.items()):
                if entry[1] <= now or key == request.cookies.get(cookie):
                    del sessions[key]
                    imports.sign_out(key)
            if len(sessions) >= 64:
                raise HTTPException(429, "slow_down")
            sid = secrets.token_urlsafe(32)
            sessions[sid] = (ADMIN_NAME, now + 8*3600)
            response.set_cookie(cookie, sid, httponly=True, samesite="strict", path="/admin", max_age=8*3600)
        return {"name": ADMIN_NAME}

    @app.post("/admin/logout")
    def logout(request: Request, response: Response):
        with lock:
            sessions.pop(request.cookies.get(cookie), None)
        imports.sign_out(request.cookies.get(cookie))
        response.delete_cookie(cookie, path="/admin")
        return {"ok": True}

    @app.get("/admin/summary")
    def overview(name=Depends(actor)):
        with engine.connect() as conn:
            return dict(name=name, page_size=library.PAGE, demo=os.getenv("SK_ADMIN_DEMO") == "1",
                        web_import=os.getenv("SK_ALLOW_WEB") == "1",
                        feed_web=os.getenv("SK_FEED_WEB") == "1",
                        **library.summary(conn))

    @app.get("/admin/lessons")
    def lessons(status: str = "", language: str = "", q: str = Query("", max_length=180),
                quality_filter: Literal["","priority","pending","ready","revise","tracked","annotated"] = "",
                preferred: Literal["en", "vi"] = "vi",
                offset: int = Query(0, ge=0), name=Depends(actor)):
        with engine.connect() as conn:
            return library.lessons(conn, status, language, q.strip(), offset, preferred, quality_filter)

    @app.post("/admin/assessment")
    def assessment(data: Assessment, name=Depends(actor)):
        with engine.begin() as conn:
            protected_change(conn,data.reason)
            if data.approve_pair:
                q = quality.case(conn, data.concept)
                pair = publication.check_pair(conn, data.concept)
                if (not q or not all(data.checks.model_dump().values())
                        or any(r["status"] != "validated" for r in pair)
                        or data.approve_pair != publication.stamp(q, pair)):
                    raise ValueError("stale_revision")
            result = quality.assess(conn,data.concept,data.en,data.vi,data.previous,name,
                                    clean(data.reason),data.checks.model_dump())
            event(conn,name,"assessment",f"{data.concept}.en{data.en}.vi{data.vi}",data.reason.strip(),result)
            if data.approve_pair:
                for row in pair:
                    review.decide(conn, row["document_id"], row["revision"], name, "approved", data.reason)
                    event(conn, name, "approve", f"{row['document_id']}.r{row['revision']}", data.reason)
            return dict(result=result)

    @app.get("/admin/publication")
    def publication_plan(name=Depends(actor)):
        with engine.connect() as conn:
            return publication.plan(conn)

    @app.post("/admin/publication")
    def publish_selected(data: Publication, name=Depends(actor)):
        with engine.begin() as conn:
            protected_change(conn, data.reason)
            release = publication.publish(conn, data.active, data.selected)
            for concept in sorted(data.selected):
                event(conn, name, "publish_pair", concept, data.reason.strip(), release)
            return dict(release=release, pairs=len(data.selected))

    @app.get("/admin/lesson/{doc}/{rev}")
    def lesson(doc: ID, rev: int, name=Depends(actor)):
        with engine.connect() as conn:
            return library.detail(conn, doc, rev)

    @app.get("/admin/batch/{batch}")
    def batch_status(batch: ID, after: int = Query(0, ge=0), name=Depends(actor)):
        with engine.connect() as conn:
            return collection.status(conn, batch, after)

    @app.post("/admin/feeds")
    def create_feeds(data: feeds.Registration, name=Depends(actor)):
        with engine.begin() as conn:
            return feeds.register(conn, data, name)

    @app.get("/admin/catalog/{section}")
    def catalog(section: Literal["sources","batches","schedules","releases","history","feeds"],
                offset: int = Query(0, ge=0), name=Depends(actor)):
        with engine.connect() as conn:
            return library.rows(conn, library.CATALOGS[section] + " LIMIT :limit OFFSET :offset",
                                offset=offset, limit=library.PAGE+1)

    @app.get("/admin/release/{release}")
    def members(release: ID, offset: int = Query(0, ge=0), name=Depends(actor)):
        with engine.connect() as conn:
            return library.rows(conn, """
                SELECT m.document_id,m.revision,r.title,r.status,r.source_id,
                       (s.source_id IS NOT NULL AND r.status='published') AS eligible
                FROM release_members m JOIN revisions r USING(document_id,revision)
                LEFT JOIN eligible_sources s USING(source_id) WHERE m.release_id=:id
                ORDER BY m.document_id LIMIT :l OFFSET :o
            """, id=release, l=library.PAGE+1, o=offset)

    @app.post("/admin/inspect")
    def inspect(probe: Probe, name=Depends(actor)):
        with engine.connect() as conn:
            lookup = Lookup(request_id=uuid4().hex, top_k=3, **probe.model_dump(exclude={"address"}))
            return library.inspect(conn, lookup, probe.address)

    @app.post("/admin/assist")
    def assistance(data: assist.Request, name=Depends(actor)):
        return assist.run(engine, data, name)

    @app.post("/admin/change")
    def change(data: Change, name=Depends(actor)):
        doc, rev, action = data.document_id, data.revision, data.action
        with engine.begin() as conn:
            protected_change(conn, data.reason)
            current = library.detail(conn, doc, rev)
            if current["status"] != data.status:
                raise ValueError("stale_revision")
            batch = current["batch_id"]
            review.require_complete(conn, batch)
            result = None
            if action in ("edit", "translate"):
                if not data.edit:
                    raise ValueError("empty_edit")
                result = library.correct(conn, current, clean(data.edit.model_dump()), translate=action == "translate")
            elif action == "validate":
                if data.status != "draft" and current["reason"] != "missing_rights":
                    raise ValueError("stale_revision")
                result = next(iter(review.validate(conn, batch, only=(doc, rev)).values()))
            elif action in ("approve", "quarantine"):
                review.decide(conn, doc, rev, name, "approved" if action == "approve" else "quarantined",
                              data.reason.strip())
            elif action == "withdraw":
                review.withdraw(conn, doc, rev, data.reason.strip())
            elif action == "publish_pair":
                ensure_active(conn, data.active)
                result = library.publish_pair(conn, current, data.peer_revision)
            elif action == "publish":
                ensure_active(conn, data.active)
                result = review.publish(conn, batch, only=(doc, rev))
            event(conn, name, action, f"{doc}.r{rev}", data.reason.strip(), result)
            return dict(result=result)

    @app.post("/admin/operate")
    def operate(data: Operation, name=Depends(actor)):
        with engine.begin() as conn:
            protected_change(conn, data.reason)
            if data.action == "rollback":
                ensure_active(conn, data.active)
                review.activate(conn, data.target)
            elif data.action == "grant":
                # Grant display only, never extend an existing retention expiry.
                expires = conn.scalar(text("SELECT expires_at FROM sources WHERE source_id=:s"),
                                      dict(s=data.target))
                collection_source = conn.scalar(text("""
                    SELECT permitted_uses @> '{"storage": true}' FROM sources WHERE source_id=:s
                """), dict(s=data.target))
                if not collection_source:
                    raise ValueError("unavailable")
                review.grant(conn, data.target, data.reason.strip(), expires)
            else:
                schedule(conn, data.target, data.minutes, data.enabled, data.immediate, once=data.once)
            event(conn, name, data.action, data.target, data.reason.strip(),
                  str(data.minutes) if data.action == "schedule" and data.enabled else None)
            return {"ok": True}

    @app.get("/pieces/{symbol}.svg")
    def piece(symbol: str):
        if len(symbol) != 1 or symbol not in "KQRBNPkqrbnp":
            raise HTTPException(404)
        return Response(chess.svg.piece(chess.Piece.from_symbol(symbol)), media_type="image/svg+xml")

    app.include_router(intake.router(imports, actor, cookie))
    app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))
    return app
