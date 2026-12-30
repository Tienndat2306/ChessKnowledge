"""Approved, explicit chess inputs. Providers never discover additional URLs."""
import csv
from hashlib import sha256
import json
import re
import time
from typing import Literal
from urllib.parse import unquote, urlsplit

import chess
from pydantic import Field

from senseiknowledge.contracts import Contract, Language
from senseiknowledge.ingest import Label, clean
from . import metadata

DAILY = "https://lichess.org/api/puzzle/daily"
ARCHIVE = "https://database.lichess.org/lichess_db_puzzle.csv.zst"
Provider = Literal["lichess_daily", "lichess_archive", "wikipedia", "wikibooks", "article", "jsonl"]
WIKI = {"wikipedia", "wikibooks"}
MIB = 1024**2


class Feed(Contract):
    kind: Provider
    language: Language = "en"
    contact: str = Field(default="", max_length=160)
    rows: int = Field(default=100, ge=1, le=10000)
    title: Label | None = None

    def check(self, locator):
        if self.kind in ("lichess_daily", "lichess_archive"):
            if locator != (DAILY if self.kind == "lichess_daily" else ARCHIVE):
                raise ValueError("invalid_feed")
        if self.contact and not re.fullmatch(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[A-Za-z]{2,}", self.contact):
            raise ValueError("contact_required")
        if self.kind in WIKI:
            url = urlsplit(locator)
            title = unquote(url.path.removeprefix("/wiki/"))
            if not self.contact:
                raise ValueError("contact_required")
            if (url.netloc != f"{self.language}.{self.kind}.org" or not url.path.startswith("/wiki/")
                    or not title.strip() or ":" in title or any(ord(c) < 32 for c in title)):
                raise ValueError("invalid_feed")

    def request(self, url):
        if self.kind in WIKI:
            # Canonical page locator remains the evidence URL. Only this adapter constructs API parameters.
            title = url.path.removeprefix("/wiki/").replace("_", " ")
            url = url.copy_with(path="/w/api.php", params={
                "action":"parse", "page":title, "prop":"text|revid", "format":"json",
                "formatversion":"2", "maxlag":"5", "disableeditsection":"1",
            })
        types = {"article":{"text/html"}, "lichess_archive":{"application/zstd","application/octet-stream",
                 "application/x-zstd"}, "jsonl":{"application/x-ndjson","application/jsonl","text/plain"}}
        return url, types.get(self.kind, {"application/json"})


def bounded(chunks, limit):
    start = time.monotonic()
    total = 0
    for block in chunks:
        total += len(block)
        if total > limit or time.monotonic()-start > 1800:
            raise ValueError("acquisition_limit")
        yield block


def archive_rows(chunks, count, known=None):
    """Read a bounded prefix of the public puzzle CSV without materializing the complete archive."""
    import zstandard

    class Stream:
        def read(self, size):
            return next(chunks, b"")

    pending = b""
    taken = 0
    seen = set()
    scanned = 0
    try:
        decoder = zstandard.ZstdDecompressor(max_window_size=64*MIB)
        # Lichess archives can begin with a skippable frame and contain multiple data frames.
        reader = decoder.stream_reader(Stream(), read_size=65536, read_across_frames=True, closefd=False)
        while block := reader.read(65536):
            pieces = (pending + block).split(b"\n")
            pending = pieces.pop()
            if len(pending) > 8192:
                raise ValueError("invalid_archive")
            for line in pieces:
                if len(line) > 8192:
                    raise ValueError("invalid_archive")
                if taken == 0 and line.startswith(b"PuzzleId,FEN,Moves,"):
                    continue
                if line.strip():
                    scanned += 1
                    if scanned > 500000:
                        raise ValueError("acquisition_limit")
                    if known is not None:
                        key = line.partition(b",")[0]
                        if re.fullmatch(rb"[A-Za-z0-9]{1,16}", key):
                            concept = "lichess.puzzle." + key.hex()
                            if concept in known or concept in seen:
                                continue
                            seen.add(concept)
                    yield line.rstrip(b"\r")+b"\n"
                    taken += 1
                    if taken == count:
                        return
    except zstandard.ZstdError:
        raise ValueError("invalid_archive") from None
    if taken != count:
        raise ValueError("invalid_archive")


def approved_blocks(policy, incoming, known=None):
    source = bounded(incoming, policy.max_bytes)
    try:
        if policy.feed.kind == "lichess_archive":
            yield from archive_rows(source, policy.feed.rows, known)
        elif policy.feed.kind == "lichess_daily":
            # Discard player profiles, ratings, clocks and game history before persistence.
            try:
                puzzle = json.loads(b"".join(source))["puzzle"]
                data = {k:puzzle[k] for k in ("id","fen","solution","themes")}
            except (KeyError, ValueError, TypeError, RecursionError):
                raise ValueError("invalid_puzzle") from None
            yield json.dumps(data, sort_keys=True).encode()
        else:
            yield from source
    finally:
        if hasattr(incoming, "close"):
            incoming.close()


def puzzle_pair(key, fen, solution, themes, source):
    if (not isinstance(key, str) or not re.fullmatch("[a-zA-Z0-9]{1,16}", key)
            or not isinstance(solution, list) or not 1 <= len(solution) <= 40
            or not isinstance(themes, list) or not isinstance(fen, str)):
        raise ValueError("invalid_puzzle")
    board = chess.Board(fen)
    if not board.is_valid():
        raise ValueError("invalid_puzzle")
    for move in solution:
        if not isinstance(move, str) or move == "0000" or board.is_game_over():
            raise ValueError("invalid_puzzle")
        board.push_uci(move)
    concept = "lichess.puzzle."+key.encode().hex()
    claim = "checkmate" if board.is_checkmate() else "legal"
    example = dict(variant="standard", start_fen=fen, moves_uci=solution, claim=claim)
    for lang in ("en","vi"):
        caption = "Tactical puzzle" if lang == "en" else "Bài tập chiến thuật"
        body = ("Find the continuation for the side to move. Replay the example to check the solution."
                if lang == "en" else "Tìm cách đi tiếp cho bên đến lượt. Phát lại ví dụ để kiểm tra lời giải.")
        yield dict(source_id=source, concept_id=concept, document_id=concept+"."+lang,
                   domain="chess", language=lang, title=f"{caption} · {key}", revision=1,
                   topic="tactics", difficulty="unrated", aliases=[s for s in themes[:12]
                   if isinstance(s,str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,60}",s)],
                   intents=["example"], text=body, example=example)


def puzzles(path, policy):
    if policy.feed.kind == "lichess_daily":
        p = json.loads(path.read_bytes())
        try:
            yield from puzzle_pair(p["id"], p["fen"], p["solution"], p["themes"], policy.source_id)
        except (ValueError, TypeError, IndexError):
            raise ValueError("invalid_puzzle") from None
        return
    with path.open(encoding="utf8") as stream:
        for line in stream:
            try:
                row = next(csv.reader([line], strict=True))
                moves = row[2].split()
                board = chess.Board(row[1])
                if not board.is_valid() or board.is_game_over() or moves[0] == "0000":
                    raise ValueError("invalid_puzzle")
                # Database FEN precedes the opponent's last move. Replay starts after that move.
                board.push_uci(moves[0])
                yield from puzzle_pair(row[0], board.fen(), moves[1:], row[7].split(), policy.source_id)
            except (csv.Error, ValueError, IndexError, TypeError):
                yield {"_reject":"invalid_puzzle"}


def articles(path, policy):
    from .connectors import Article
    from types import SimpleNamespace

    feed = policy.feed
    title = feed.title or unquote(urlsplit(policy.locator).path.split("/")[-1]).replace("_"," ") or policy.source_id
    html = path.read_text("utf-8-sig")
    if feed.kind in WIKI:
        try:
            page = json.loads(html)["parse"]
            title = page["title"]
            if not isinstance(title, str) or not isinstance(page["text"], str) or page.get("redirects"):
                raise ValueError("unexpected_response")
            html = "<article>"+page["text"]+"</article>"
        except (TypeError, KeyError, ValueError, RecursionError):
            raise ValueError("unexpected_response") from None
    parser = Article()
    parser.feed(html)
    body = clean(parser.extract())
    if not body or len(body) > 1_000_000:
        raise ValueError("invalid_document_text")
    concept = "feed."+sha256(policy.locator.encode()).hexdigest()[:24]
    for heading, text, key in metadata.sections(body, SimpleNamespace(title=clean(title)[:275],concept_id=concept)):
        yield from metadata.lessons(policy, heading, text, key, language=feed.language)


def prepare(path, policy, destination):
    iterator = puzzles if policy.feed.kind.startswith("lichess_") else articles
    with destination.open("xb") as out:
        for i, item in enumerate(iterator(path, policy), 1):
            if i > 20000:
                raise ValueError("processing_limit")
            out.write(json.dumps(item, ensure_ascii=False).encode()+b"\n")
        if not out.tell():
            raise ValueError("empty_input")
