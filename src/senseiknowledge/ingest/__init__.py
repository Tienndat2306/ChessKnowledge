"""Bounded, local UTF-8 import. One immutable manifest per batch."""
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, StrictBool, ValidationError, field_validator
from sqlalchemy import text

from senseiknowledge.contracts import Contract, Domain, Example, Language
from senseiknowledge.validation import parse_pgn

ID = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,127}$")]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
PARSER = "local-1"
LIMIT = 256 * 1024


class Manifest(Contract):
    batch_id: ID
    source_id: ID
    owner: Label
    locator: Label
    attribution: Label
    storage: StrictBool
    files: list[ID] = Field(min_length=1, max_length=500)


class Lesson(Contract):
    source_id: ID
    document_id: ID
    concept_id: ID
    revision: int = Field(ge=1, le=2147483647)
    language: Language
    domain: Domain
    title: Label
    topic: ID
    difficulty: ID
    aliases: list[Label] = Field(default_factory=list, max_length=32)
    intents: list[Literal["definition", "explanation", "defense", "example", "rules", "strategy"]] = Field(
        default_factory=list, max_length=6)
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50000)]
    example: Example | None = None
    status: Literal["draft"] = "draft"

    @field_validator("intents")
    @classmethod
    def unique_intents(cls, values):
        if len(values) != len(set(values)):
            raise ValueError("duplicate_intent")
        return sorted(values)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_file(path: Path) -> bytes:
    if not path.is_file() or path.is_symlink():
        raise ValueError("Expected a regular local file")
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("File exceeds 256 KiB")
    return raw


def clean(value):
    if isinstance(value, list):
        return [clean(item) for item in value]
    if isinstance(value, dict):
        return {key: clean(item) for key, item in value.items()}
    if isinstance(value, str):
        value.encode("utf-8")
        if re.search(r"[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]", value):
            raise ValueError("unsafe_control")
        return unicodedata.normalize("NFC", value.strip())
    return value


def parse(raw: bytes, filename: str) -> Lesson:
    content = raw.decode("utf-8-sig").replace("\r\n", "\n")
    if filename.endswith(".md"):
        if not content.startswith("---\n") or "\n---\n" not in content[4:]:
            raise ValueError("missing_json_front_matter")
        header, body = content[4:].split("\n---\n", 1)
        data = json.loads(header)
        if not isinstance(data, dict) or "text" in data:
            raise ValueError("invalid_front_matter")
        data["text"] = re.sub(r"(?m)^#{1,6}\s+", "", body)
    elif filename.endswith(".json"):
        data = json.loads(content)
    else:
        raise ValueError("unsupported_format")
    if not isinstance(data, dict):
        raise ValueError("expected_object")
    if "pgn" in data:
        if "example" in data or not isinstance(data["pgn"], str):
            raise ValueError("ambiguous_example")
        data["example"] = parse_pgn(data.pop("pgn"), data.pop("claim", "legal")).model_dump()
    lesson = Lesson.model_validate(clean(data))
    if lesson.domain != "chess":
        raise ValueError("chess_only")
    if lesson.document_id != f"{lesson.concept_id}.{lesson.language}":
        raise ValueError("inconsistent_document")
    return lesson


def store(conn, manifest, filename, raw, *, locator=None):
    lesson = parse(raw, filename)
    if lesson.source_id != manifest.source_id:
        raise ValueError("wrong_source")
    # Preserve the normalized digest of every pre-intent lesson.
    data = lesson.model_dump()
    if not lesson.intents:
        del data["intents"]
    payload = json.dumps(data, ensure_ascii=False, sort_keys=True)
    params = dict(lesson.model_dump(), payload=payload, digest=digest(payload.encode()),
                  locator=locator or f"{manifest.locator}/{filename}")
    old = conn.execute(text("""
        SELECT domain, topic, difficulty, document_id FROM documents
        WHERE concept_id=:concept_id
    """), params).mappings().all()
    if any(row["domain"] != lesson.domain or (row["document_id"] == lesson.document_id and
           (row["topic"], row["difficulty"]) != (lesson.topic, lesson.difficulty)) for row in old):
        raise ValueError("conflicting_document_metadata")
    conn.execute(text("""
        INSERT INTO documents(document_id, concept_id, domain, language, topic, difficulty)
        VALUES (:document_id,:concept_id,:domain,:language,:topic,:difficulty)
        ON CONFLICT DO NOTHING
    """), params)
    current = conn.execute(text("""
        SELECT revision, normalized_digest FROM revisions
        WHERE document_id=:document_id ORDER BY revision DESC LIMIT 1
    """), params).first()
    if current and current.revision >= lesson.revision:
        if current != (lesson.revision, params["digest"]):
            raise ValueError("revision_conflict")
    else:
        conn.execute(text("""
            INSERT INTO revisions(document_id,revision,source_id,locator,title,normalized_digest,payload)
            VALUES (:document_id,:revision,:source_id,:locator,:title,:digest,CAST(:payload AS jsonb))
        """), params)
    return lesson.document_id, lesson.revision


def ingest(conn, directory: Path):
    manifest = Manifest.model_validate(clean(json.loads(read_file(directory / "manifest.json"))))
    if not manifest.storage:
        raise ValueError("Local retention permission required")
    if len(set(manifest.files)) != len(manifest.files):
        raise ValueError("Duplicate filenames")
    params = manifest.model_dump()
    conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
    if conn.scalar(text("""
        SELECT EXISTS(SELECT 1 FROM collections WHERE batch_id=:batch_id)
            OR EXISTS(SELECT 1 FROM collectors WHERE source_id=:source_id)
    """), params):
        raise ValueError("Use collect for registered sources and reserved batches")
    conn.execute(text("""
        INSERT INTO sources(source_id, locator, owner_name, attribution, permitted_uses)
        VALUES (:source_id,:locator,:owner,:attribution,
                '{"storage": true, "display": false, "embedding": false, "cloud": false, "training": false}')
        ON CONFLICT DO NOTHING
    """), params)
    if not conn.scalar(text("""
        SELECT true FROM sources WHERE source_id=:source_id AND locator=:locator
        AND owner_name=:owner AND attribution=:attribution AND revoked_at IS NULL
        AND (expires_at IS NULL OR expires_at>now()) AND permitted_uses @> '{"storage": true}'
        FOR SHARE
    """), params):
        raise ValueError("Source unavailable or metadata changed")
    previous = dict(conn.execute(text("""
        SELECT filename,run_id FROM batch_items WHERE batch_id=:batch_id
    """), params).all())
    if previous and set(previous) != set(manifest.files):
        raise ValueError("Changed batch requires a new batch_id")
    results = {}
    for filename in manifest.files:
        raw = read_file(directory / filename)
        parser = PARSER + Path(filename).suffix
        run = digest(f"{manifest.source_id}:{digest(raw)}:{parser}".encode())
        if previous and previous[filename] != run:
            raise ValueError("Changed file requires a new batch_id")
        values = dict(params, run=run, digest=digest(raw), raw=raw, parser=parser, filename=filename)
        existing = conn.execute(text("""
            SELECT b.document_id,b.revision,i.rejection_reason
            FROM imports i JOIN batch_items b USING(run_id) WHERE run_id=:run LIMIT 1
        """), values).first()
        if existing:
            doc, rev, error = existing
        else:
            try:
                with conn.begin_nested():
                    doc, rev = store(conn, manifest, filename, raw)
                error = None
            except (ValueError, RecursionError, TypeError) as exc:
                doc, rev = None, None
                if isinstance(exc, ValidationError):
                    error = "invalid_schema"
                elif isinstance(exc, json.JSONDecodeError):
                    error = "invalid_json"
                elif isinstance(exc, UnicodeError):
                    error = "invalid_utf8"
                else:
                    error = str(exc) if re.fullmatch("[a-z_]+", str(exc)) else "invalid_input"
            conn.execute(text("""
                INSERT INTO imports(run_id,source_id,raw_digest,parser_revision,stage,original,
                                    rejection_reason,checkpoint,counts)
                VALUES (:run,:source_id,:digest,:parser,:stage,:raw,:error,
                        jsonb_build_object('filename',CAST(:filename AS text)),CAST(:counts AS jsonb))
            """), dict(values, stage="quarantined" if error else "parsed", error=error,
                       counts=json.dumps({"parsed": int(not error), "rejected": int(bool(error))})))
        conn.execute(text("""
            INSERT INTO batch_items VALUES (:batch_id,:filename,:run,:doc,:rev)
            ON CONFLICT (batch_id,filename) DO NOTHING
        """), dict(values, doc=doc, rev=rev))
        results[filename] = error or f"{doc}.r{rev}"
    return results
