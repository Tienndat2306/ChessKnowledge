"""Register a finite list of authorized inputs. No acquisition in the HTTP request."""
from datetime import datetime, timezone
import os
from typing import Literal
from urllib.parse import quote, unquote, urlsplit

from fastapi import HTTPException
from pydantic import Field
from sqlalchemy import text

from senseiknowledge import collection
from senseiknowledge.collection.connectors import Policy
from senseiknowledge.collection.feeds import ARCHIVE, DAILY, MIB, Feed, Provider, WIKI
from senseiknowledge.contracts import Contract, Language
from senseiknowledge.ingest import ID, Label, clean


class Registration(Contract):
    source_id: ID
    kind: Provider
    targets: list[Label] = Field(default_factory=list, max_length=25)
    owner: Label
    attribution: Label
    evidence: Label
    storage: bool
    fetch: bool
    chess: bool
    display: bool = False
    embedding: bool = False
    expires: Label | None = None
    language: Language = "en"
    contact: str = Field(default="", max_length=160)
    rows: int = Field(default=100, ge=1, le=10000)
    max_mb: int = Field(default=128, ge=1, le=16384)
    minutes: int = Field(default=1440, ge=1, le=525600)
    mode: Literal["pause","once","now","later"] = "pause"

    def policies(self):
        if not self.storage or not self.fetch or not self.chess:
            raise HTTPException(422, "feed_consent")
        if self.expires:
            end = datetime.fromisoformat(self.expires)
            if end.tzinfo is None or end <= datetime.now(timezone.utc):
                raise HTTPException(422, "expired_permission")
        if self.kind in ("lichess_daily","lichess_archive"):
            if self.targets:
                raise HTTPException(422, "invalid_feed")
            urls = [DAILY if self.kind == "lichess_daily" else ARCHIVE]
        elif self.kind in WIKI:
            if not self.contact:
                raise HTTPException(422, "contact_required")
            urls = []
            for name in self.targets:
                title = name.replace(" ", "_")
                if title.startswith("https://"):
                    page = urlsplit(title)
                    if (page.netloc != f"{self.language}.{self.kind}.org" or not page.path.startswith("/wiki/")
                            or page.query or page.fragment):
                        raise HTTPException(422, "invalid_feed")
                    title = unquote(page.path[6:])
                if any(s in title for s in (":", "#", "?", "\\", "|", "..")):
                    raise HTTPException(422, "invalid_feed")
                urls.append(f"https://{self.language}.{self.kind}.org/wiki/"+quote(title, safe="/()_-"))
        else:
            urls = self.targets
        if not urls or len(set(urls)) != len(urls):
            raise HTTPException(422, "invalid_feed")
        if self.kind == "jsonl" and len(urls) > 1:
            raise HTTPException(422, "invalid_feed")
        if len({urlsplit(url).netloc for url in urls}) != 1:
            raise HTTPException(422, "single_host")
        minimum = {"lichess_daily":3600,"lichess_archive":86400,"jsonl":3600}.get(self.kind, 60)
        if self.mode in ("now","later") and self.minutes*60 < minimum:
            raise HTTPException(422, "interval_too_short")
        common = clean(self.model_dump(include={"owner","attribution","evidence","display","embedding","expires"}))
        for i, url in enumerate(urls, 1):
            feed = Feed(kind=self.kind, language=self.language, rows=self.rows,
                        contact=self.contact if self.kind in WIKI else "")
            key = self.source_id if len(urls) == 1 else f"{self.source_id}.{i:02}"
            size = {"lichess_daily":1, "lichess_archive":64, "jsonl":self.max_mb}.get(self.kind, 8)
            yield Policy(source_id=key, storage=True, locator=url, feed=feed,
                         format="jsonl", normalize=self.kind!="jsonl", interval_seconds=minimum,
                         max_bytes=size*MIB, **common)


def register(conn, data, name):
    from .scheduler import event, schedule

    if data.mode != "pause" and os.getenv("SK_FEED_WEB") != "1":
        raise HTTPException(409, "feeds_disabled")
    try:
        policies = list(data.policies())
    except ValueError:
        raise HTTPException(422, "invalid_feed") from None
    ids = []
    conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
    for policy in policies:
        if conn.scalar(text("SELECT 1 FROM sources WHERE source_id=:s OR locator=:url"),
                       {"s":policy.source_id,"url":policy.locator}):
            raise HTTPException(409, "source_exists")
        source = collection.register(conn, policy)
        minutes = max(data.minutes, policy.interval_seconds//60)
        schedule(conn, source, minutes, data.mode!="pause", data.mode in ("once","now"),
                 once=data.mode=="once")
        event(conn, name, "register_feed", source, policy.evidence, data.mode)
        ids.append(source)
    return {"sources":ids, "mode":data.mode}
