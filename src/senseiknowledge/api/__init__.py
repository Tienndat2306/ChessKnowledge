import hmac
import os
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.security import HTTPBearer
from sqlalchemy import create_engine

from senseiknowledge.contracts import Failure, Lookup, Result
from senseiknowledge.retrieval import active_release
from senseiknowledge.settings import database_url, secret

BODY_LIMIT = 8192
RESPONSE_LIMIT = 32768
ERRORS = {401: "unauthorized", 422: "invalid_request", 429: "rate_limited", 503: "not_ready"}


def failure(status: int):
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else {}
    return JSONResponse({"error": {"code": ERRORS[status]}}, status, headers)


def create_app() -> FastAPI:
    token = secret("SK_READ_TOKEN")
    url = database_url()
    if not token.isascii() or not token.isprintable() or " " in token or token == url.password:
        raise ValueError("Use a distinct ASCII bearer token")
    if os.getenv("SK_SEARCH_MODE", "lexical") != "lexical":
        raise ValueError("Only lexical mode is available")
    engine = create_engine(url, pool_timeout=2, connect_args={
        "connect_timeout": 2, "options": "-c default_transaction_read_only=on -c statement_timeout=2000",
    })

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="SenseiKnowledge", version="1.0", lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    bearer = HTTPBearer(auto_error=False)
    # One private client credential in v1, one process per local container.
    window, count = 0, 0

    async def guard(request: Request):
        nonlocal window, count
        auth = await bearer(request)
        if (not auth or len(request.headers.getlist("authorization")) != 1
                or not hmac.compare_digest(auth.credentials.encode(), token.encode())):
            return failure(401)
        minute = int(time.monotonic() // 60)
        if minute != window:
            window, count = minute, 0
        count += 1
        if count > 60:
            return failure(429)
        if ("cookie" in request.headers or request.url.query
                or request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json"):
            return failure(422)
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > BODY_LIMIT:
                return failure(422)
            body.extend(chunk)
        try:
            body.decode("utf-8")
        except UnicodeDecodeError:
            return failure(422)
        request._body = bytes(body)

    class PrivateRoute(APIRoute):
        def get_route_handler(self):
            handle = super().get_route_handler()

            async def protected(request):
                rejection = await guard(request)
                if rejection is not None:
                    return rejection
                return await handle(request)

            return protected

    @app.middleware("http")
    async def protect(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return failure(422)

    @app.get("/health/live")
    def live() -> dict[str, str]:
        return {"status": "live"}

    @app.get("/health/ready", responses={503: {"model": Failure}})
    def ready() -> dict[str, str]:
        if not active_release(engine):
            return failure(503)
        return {"status": "ready"}

    app.router.route_class = PrivateRoute

    @app.post("/v1/retrieve", dependencies=[Depends(bearer)], response_model=Result,
              responses={code: {"model": Failure} for code in ERRORS})
    def retrieve(lookup: Lookup):
        release = active_release(engine)
        if not release:
            return failure(503)
        # SK-02 will populate hits after rights and review filtering.
        result = Result(schema_version="1.0", request_id=lookup.request_id,
                        release_id=release, strategy="lexical", status="no_match", hits=[])
        result.check_request(lookup)
        response = JSONResponse(result.model_dump(exclude_none=True))
        return response if len(response.body) <= RESPONSE_LIMIT else failure(503)

    return app
