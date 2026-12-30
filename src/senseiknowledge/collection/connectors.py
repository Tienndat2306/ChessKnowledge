"""Bounded acquisition of a single operator-approved input. Never follow links."""
from hashlib import sha256
from html.parser import HTMLParser
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import time
from typing import Literal
from urllib.parse import urlsplit

import httpx
from pydantic import Field, model_validator
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from senseiknowledge.contracts import Contract, Language
from .feeds import Feed
from senseiknowledge.ingest import ID, Label, clean, read_file


class Profile(Contract):
    concept_id: ID
    language: Language
    title: Label
    topic: ID
    domain: Literal["chess"] = "chess"
    difficulty: ID = "beginner"
    aliases: list[Label] = Field(default_factory=list, max_length=32)


Format = Literal["jsonl", "pdf", "html", "md", "json", "doc", "docx", "txt", "xlsx",
                 "xls", "csv", "pgn", "png", "jpg", "jpeg", "tif", "tiff"]


class Policy(Contract):
    source_id: ID
    owner: Label
    attribution: Label
    locator: Label
    evidence: Label
    storage: bool
    display: bool = False
    embedding: bool = False
    cloud: bool = False
    training: bool = False
    expires: Label | None = None
    format: Format
    feed: Feed | None = None
    normalize: bool = False
    infer_metadata: bool = True
    profile: Profile | None = None
    max_bytes: int = Field(default=16*1024**2, ge=1, le=16*1024**3)
    interval_seconds: int = Field(default=60, ge=1, le=86400)

    @model_validator(mode="after")
    def valid(self):
        if self.evidence.strip().lower() in ("", "none", "unknown", "pending", "tbd"):
            raise ValueError("permission_evidence_required")
        if self.feed:
            if not self.remote or self.format != "jsonl" or self.normalize != (self.feed.kind != "jsonl"):
                raise ValueError("invalid_feed")
            self.feed.check(self.locator)
        elif self.normalize and (not self.uploaded or self.format in ("json", "jsonl")):
            raise ValueError("invalid_format")
        if not self.normalize and self.format not in ("json", "jsonl", "md", "pdf", "html"):
            raise ValueError("invalid_format")
        rows = self.format in ("jsonl", "json", "xlsx", "xls", "csv", "pgn")
        if (self.normalize or self.format != "md") and (self.profile is None) != rows:
            raise ValueError("document_profile_required")
        if not self.normalize and self.format != "jsonl" and self.max_bytes > 16*1024**2:
            raise ValueError("document_too_large")
        if not self.storage and (self.display or self.embedding or self.cloud or self.training):
            raise ValueError("reference_only")
        if self.remote:
            if self.format not in ("html", "pdf", "jsonl"):
                raise ValueError("invalid_https_locator")
            url = urlsplit(self.locator)
            if (not url.hostname or url.port not in (None, 443) or url.username is not None
                    or url.query or url.fragment or "\\" in self.locator or any(c.isspace() for c in self.locator)):
                raise ValueError("invalid_https_locator")
        elif self.uploaded:
            if not re.fullmatch(r"upload/[\w][\w. ()-]{0,179}", self.locator):
                raise ValueError("invalid_filename")
        else:
            if not re.fullmatch(r"inbox/[a-zA-Z0-9][a-zA-Z0-9._-]{0,180}", self.locator):
                raise ValueError("expected_inbox_file")
        return self

    @property
    def remote(self):
        return self.locator.startswith("https://")

    @property
    def uploaded(self):
        return self.locator.startswith("upload/")


def policy_file(path):
    try:
        return Policy.model_validate(clean(json.loads(read_file(path))))
    except (ValueError, TypeError, RecursionError):
        raise ValueError("Invalid source policy") from None


def safe_path(root: Path, *components):
    target = root.resolve()
    for component in components:
        if Path(component).name != component or component in ("", ".", ".."):
            raise ValueError("invalid_storage_path")
        target = target / component
        if target.is_symlink() or not target.resolve().is_relative_to(root.resolve()):
            raise ValueError("unsafe_storage_path")
    return target


def public_host(locator):
    host = httpx.URL(locator).raw_host.decode("ascii")
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    ips = [ipaddress.ip_address(addr[4][0]) for addr in addresses]
    if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
        raise ValueError("public_https_only")
    return str(next((ip for ip in ips if ip.version == 4), ips[0]))


def blocks(policy, root):
    if policy.uploaded:
        raise ValueError("one_time_upload")
    if not policy.remote:
        path = safe_path(root, *policy.locator.split("/"))
        if not path.is_file() or path.stat().st_size > policy.max_bytes:
            raise ValueError("missing_or_oversize_file")
        with path.open("rb") as stream:
            yield from iter(lambda: stream.read(65536), b"")
        return
    if os.getenv("SK_FEED_WEB" if policy.feed else "SK_ALLOW_WEB") != "1":
        raise ValueError("web_collector_disabled")
    accepted = {"pdf": {"application/pdf"}, "html": {"text/html"},
                "jsonl": {"application/x-ndjson", "application/jsonl", "text/plain"}}
    try:
        # Connect to the checked address without a second DNS lookup. TLS still verifies the host.
        url = httpx.URL(policy.locator)
        if policy.feed:
            url, accepted["jsonl"] = policy.feed.request(url)
        address = public_host(policy.locator)
        host = url.raw_host.decode("ascii")
        headers = {"Accept-Encoding": "identity", "Host": url.netloc.decode("ascii"),
                   "User-Agent": "SenseiKnowledge/1.0"}
        if policy.feed and policy.feed.contact:
            headers["User-Agent"] = f"SenseiKnowledge/1.0 ({policy.feed.contact})"
        with httpx.Client(timeout=15, trust_env=False) as client, client.stream(
                "GET", url.copy_with(host=address), headers=headers,
                extensions={"sni_hostname": host}, follow_redirects=False) as response:
            kind = response.headers.get("content-type", "").split(";")[0].lower()
            if policy.feed and response.status_code == 429:
                raise ValueError("rate_limited")
            if (response.status_code != 200 or kind not in accepted[policy.format]
                    or response.headers.get("content-encoding", "identity") != "identity"):
                raise ValueError("unexpected_response")
            if (not policy.feed or policy.feed.kind != "lichess_archive") and int(response.headers.get("content-length", "0")) > policy.max_bytes:
                raise ValueError("file_too_large")
            yield from response.iter_raw(chunk_size=65536)
    except (httpx.HTTPError, httpx.InvalidURL):
        raise ValueError("download_failed") from None


def acquire(policy, root, destination, *, known=None):
    digest = sha256()
    start = time.monotonic()
    with destination.open("xb") as out:
        incoming = blocks(policy, root)
        if policy.feed:
            from .feeds import approved_blocks
            incoming = approved_blocks(policy, incoming, known)
        for block in incoming:
            if out.tell() + len(block) > policy.max_bytes or time.monotonic() - start > 1800:
                raise ValueError("acquisition_limit")
            digest.update(block)
            out.write(block)
        if not out.tell():
            raise ValueError("empty_input")
        out.flush()
        os.fsync(out.fileno())
        return digest.hexdigest(), out.tell()


class Article(HTMLParser):
    """Accept a single article, excluding navigation and executable content."""
    ignored = {"head", "script", "style", "nav", "footer", "aside", "form", "noscript", "svg", "iframe", "template"}

    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = []
        self.count = 0
        self.active = False

    def handle_starttag(self, tag, attrs):
        if tag in self.ignored:
            self.hidden.append(tag)
        if self.hidden:
            return
        if tag == "article":
            self.count += 1
            self.active = True
        if self.active and tag in {"p", "br", "li", "div", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
        elif tag == "article":
            self.active = False

    def handle_data(self, data):
        if self.active and not self.hidden:
            self.parts.append(data)

    def extract(self):
        self.close()
        if self.count != 1 or self.active or self.hidden:
            raise ValueError("expected_one_article")
        return "\n".join(" ".join(line.split()) for line in "".join(self.parts).splitlines() if line.strip())


def extract_document(path, policy):
    if policy.format == "md":
        body = path.read_text("utf-8-sig")
        if body.startswith("---\n"):
            raise ValueError("use_structured_markdown")
        body = re.sub(r"(?m)^#{1,6}\s+", "", body)
    elif policy.format == "html":
        parser = Article()
        parser.feed(path.read_text("utf-8-sig"))
        body = parser.extract()
    else:
        try:
            with path.open("rb") as stream:
                reader = PdfReader(stream, strict=True)
                if reader.is_encrypted or not 1 <= len(reader.pages) <= 40:
                    raise ValueError("unsupported_pdf")
                pages = []
                for page in reader.pages:
                    page_text = page.extract_text().strip()
                    if not page_text or sum(map(len, pages)) + len(page_text) > 50000:
                        raise ValueError("invalid_pdf_text")
                    pages.append(page_text)
                body = "\n\n".join(pages)
        except (PyPdfError, KeyError, IndexError, TypeError, AttributeError, OverflowError, RecursionError):
            raise ValueError("invalid_pdf") from None
    if not body.strip() or len(body) > 50000:
        raise ValueError("invalid_document_text")
    return body
