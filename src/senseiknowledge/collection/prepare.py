"""Convert authorized uploads to bounded SK-05 records in an isolated subprocess."""
import csv
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile

from senseiknowledge.ingest import LIMIT, clean, parse
from . import metadata
from .connectors import Policy, extract_document

MIB = 1024**2
TABLES = {"xlsx", "xls", "csv"}
PICTURES = {"png", "jpg", "jpeg", "tiff", "tif"}
AUTO = TABLES | PICTURES | {"pgn", "txt", "doc", "docx"}
ERRORS = {"empty_input", "bad_table", "processing_limit", "unreadable_input", "missing_tool",
          "invalid_utf8", "unsupported_pdf", "ocr_empty", "use_structured_markdown"}


def command(*args):
    try:
        result = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, check=True, timeout=45)
    except FileNotFoundError:
        raise ValueError("missing_tool") from None
    except subprocess.CalledProcessError:
        raise ValueError("unreadable_input") from None
    except subprocess.TimeoutExpired:
        raise ValueError("processing_limit") from None
    if len(result.stdout) > 16*MIB:
        raise ValueError("processing_limit")
    return result.stdout.decode("utf8").strip(" \r\n\t")


def ocr(path):
    value = command("tesseract", path, "stdout", "-l", "eng+vie", "--psm", "6")
    if not value:
        raise ValueError("ocr_empty")
    return value


def pdf(path):
    info = command("pdfinfo", path)
    count = int(re.search(r"(?m)^Pages:\s+(\d+)", info)[1])
    if not 1 <= count <= 500 or not re.search(r"(?m)^Encrypted:\s+no", info):
        raise ValueError("unsupported_pdf")
    raw = command("pdftotext", "-layout", path, "-")
    pages = raw.split("\f")
    converted = []
    for i in range(count):
        body = pages[i].strip() if i < len(pages) else ""
        if not body:
            stem = path.parent / "scan"
            image = stem.with_suffix(".png")
            try:
                command("pdftoppm", "-f", str(i+1), "-l", str(i+1), "-scale-to", "2200",
                        "-png", "-singlefile", path, stem)
                body = ocr(image)
            finally:
                image.unlink(missing_ok=True)
        converted.append(body)
    return "\n\n".join(converted)


def docx(path):
    from defusedxml.ElementTree import fromstring
    with ZipFile(path) as archive:
        tree = fromstring(archive.read("word/document.xml"))
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    for p in tree.iter(ns+"p"):
        style = p.find(ns+"pPr/"+ns+"pStyle")
        title = style is not None and style.get(ns+"val", "").lower() in (
            "heading1", "heading2", "heading3", "title")
        body = "".join(t.text or "" for t in p.iter(ns+"t")).strip()
        if body:
            yield ("# " if title else "")+body


def document(path, policy):
    fmt = policy.format
    if fmt in PICTURES:
        with path.open("rb") as stream:
            if not stream.read(8).startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"II*\0", b"MM\0*")):
                raise ValueError("unreadable_input")
        return ocr(path)
    if fmt == "pdf":
        return pdf(path)
    if fmt == "docx":
        return "\n".join(docx(path))
    if fmt == "doc":
        return command("antiword", "-m", "UTF-8.txt", path)
    if fmt == "html":
        return extract_document(path, policy)
    value = path.read_text("utf-8-sig")
    if fmt == "md" and value.startswith("---\n"):
        raise ValueError("use_structured_markdown")
    return value


def cells(path, fmt):
    if fmt == "csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            yield from csv.reader(f, strict=True)
    elif fmt == "xlsx":
        import openpyxl
        with path.open("rb") as f:
            book = openpyxl.load_workbook(f, read_only=True, data_only=False, keep_links=False)
            try:
                sheet = book.worksheets[0]
                if (sheet.max_column or 0) > 64:
                    raise ValueError("bad_table")
                for row in sheet.rows:
                    yield [c.value if c.data_type != "f" else None for c in row]
            finally:
                book.close()
    else:
        import xlrd
        book = xlrd.open_workbook(str(path), on_demand=True)
        try:
            sheet = book.sheet_by_index(0)
            for i in range(sheet.nrows):
                yield sheet.row_values(i)
        finally:
            book.release_resources()


def table(path, policy):
    rows = cells(path, policy.format)
    keys = [str(k).strip().lower() for k in next(rows, [])]
    allowed = {"title", "text", "concept_id", "language", "domain", "topic", "difficulty"}
    if not {"title", "text"} <= set(keys) <= allowed or len(set(keys)) != len(keys):
        raise ValueError("bad_table")
    for i, row in enumerate(rows, 1):
        if not any(row):
            continue
        data = dict(zip(keys, (str(v or "").strip() for v in row)))
        if len(row) != len(keys) or not data.get("text") or not data.get("title"):
            yield {"_reject":"bad_table"}
            continue
        concept = data.pop("concept_id", "") or policy.source_id[:105]+f".r{i}"
        yield from metadata.lessons(policy, data.pop("title"), data.pop("text"), concept, **data)


def games(path):
    import chess
    import chess.pgn
    import logging
    logging.getLogger("chess.pgn").disabled = True
    with path.open(encoding="utf-8-sig") as stream:
        while (game := chess.pgn.read_game(stream)) is not None:
            if game.errors or game.headers.get("Variant", "Standard").lower() != "standard":
                yield {"_reject":"invalid_san"}
                continue
            if game.headers.get("FEN", chess.STARTING_FEN) != chess.STARTING_FEN or game.headers.get("SetUp") == "1":
                yield {"_reject":"invalid_setup"}
                continue
            yield dict(kind="game", moves_uci=[m.uci() for m in game.mainline_moves()],
                       result=game.headers["Result"])


def records(path, policy):
    if policy.format in ("docx", "xlsx"):
        with ZipFile(path) as z:
            if len(z.infolist()) > 4096 or sum(i.file_size for i in z.infolist()) > 96*MIB:
                raise ValueError("processing_limit")
    if policy.format == "pgn":
        yield from games(path)
    elif policy.format in TABLES:
        yield from table(path, policy)
    else:
        body = clean(document(path, policy))
        if len(body) > 4_000_000:
            raise ValueError("processing_limit")
        for title, text, concept in metadata.sections(body, policy.profile):
            yield from metadata.lessons(policy, title, text, concept)


def write(path, policy):
    total = 0
    with path.with_name("prepared").open("xb") as out:
        for item in records(path, policy):
            total += 1
            raw = json.dumps(item, ensure_ascii=False).encode()+b"\n"
            if len(raw) > LIMIT:
                raw = b'{"_reject":"row_too_large"}\n'
            elif "_reject" not in item and item.get("kind") != "game":
                try:
                    parse(raw, "lesson.json")
                except ValueError:
                    if policy.format not in TABLES:
                        raise ValueError("unreadable_input") from None
                    raw = b'{"_reject":"invalid_schema"}\n'
            out.write(raw)
            if out.tell() > 256*MIB or total > 500000:
                raise ValueError("processing_limit")
    if total == 0:
        raise ValueError("empty_input")
    return total


def convert(path, policy):
    # No DB credentials, API keys or user-controlled command arguments in the child.
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TEMP", "TMP") if k in os.environ}
    env.update(PYTHONPATH=str(Path(__file__).resolve().parents[2]), PYTHONDONTWRITEBYTECODE="1",
               LANG="C.UTF-8", OMP_THREAD_LIMIT="1", OPENBLAS_NUM_THREADS="1")
    try:
        child = subprocess.run([sys.executable, "-m", __spec__.name, str(path)],
                               input=policy.model_dump_json().encode(), env=env, timeout=300,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise ValueError("processing_limit") from None
    value = child.stdout.decode("ascii", errors="ignore").strip()
    if child.returncode or not value.isdigit():
        raise ValueError(value if value in ERRORS else "unreadable_input")
    return int(value)


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (2**31, 2**31))
        resource.setrlimit(resource.RLIMIT_FSIZE, (256*MIB, 256*MIB))
    try:
        print(write(Path(sys.argv[1]), Policy.model_validate_json(sys.stdin.buffer.read())))
    except UnicodeError:
        print("invalid_utf8")
    except Exception as exc:
        print(str(exc) if str(exc) in ERRORS else "unreadable_input")
