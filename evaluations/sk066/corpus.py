"""Disposable lexical index and permission-limited exact vector baseline."""
import json

import numpy as np
from sqlalchemy import text

from senseiknowledge.contracts import Hit
from senseiknowledge.indexing import chunks
from senseiknowledge.ingest import Lesson
from senseiknowledge.retrieval import lexical
from senseiknowledge.retrieval.query import parameters
from senseiknowledge.review import index_lesson
from senseiknowledge.validation import replay

from ..model import Encoder
from .study import POLICY, questions

SCHEMA = (
    "documents(document_id text PRIMARY KEY, concept_id text, language text, domain text)",
    "revisions(document_id text,revision int,source_id text,title text,payload jsonb,status text)",
    "eligible_sources(source_id text PRIMARY KEY,attribution text)",
    "examples(document_id text,revision int,validation jsonb,variant text,start_fen text,"
    "moves_uci text[],claim text)",
    "chunks(chunk_id text PRIMARY KEY,document_id text,revision int,ordinal int,section_path text,"
    "body text,aliases text[],language text,token_count int,keywords text[],search_vector tsvector)",
    "releases(release_id text,active boolean,strategy text,published_at timestamptz)",
    "release_members(release_id text,document_id text,revision int)",
)


def build(conn, snapshot):
    if conn.engine.url.host != "127.0.0.1" or conn.scalar(text("SELECT to_regclass('revisions')")):
        raise ValueError("Expected empty loopback database")
    for definition in SCHEMA:
        conn.execute(text("CREATE TEMP TABLE " + definition))
    conn.execute(text("SET LOCAL search_path = pg_temp, pg_catalog"))
    conn.execute(text("INSERT INTO releases VALUES (:id,true,'lexical',now())"),
                 dict(id=snapshot["active"]))
    hits, vectors, games, live = {}, {"vi": [], "en": []}, {}, set()
    for row in snapshot["rows"]:
        lesson = Lesson.model_validate(row["payload"])
        key = lesson.concept_id, lesson.language
        if lesson.domain != "chess" or key in hits:
            raise ValueError(key)
        item, = chunks(lesson)
        data = dict(lesson.model_dump(), payload=json.dumps(row["payload"]),
                    state=row["status"], attribution=row["attribution"],
                    scope=snapshot["active"] if row["live"] else "study")
        hits[key] = Hit(chunk_id=item["chunk_id"], **{k: data[k] for k in Hit.model_fields
                                                     if k != "chunk_id"})
        if row["live"]:
            live.add(key)
        if row["embedding"]:
            if lesson.source_id != "feed-5d6ad4af" or not row["game"]:
                raise ValueError("Unexpected embedding permission or missing game")
            vectors[lesson.language].append(hits[key])
            games[lesson.concept_id] = row["game"]
        for sql in (
            "documents VALUES (:document_id,:concept_id,:language,:domain)",
            "revisions VALUES (:document_id,:revision,:source_id,:title,:payload,:state)",
            "eligible_sources VALUES (:source_id,:attribution) ON CONFLICT DO NOTHING",
            "release_members VALUES (:scope,:document_id,:revision)",
        ):
            conn.execute(text("INSERT INTO " + sql), data)
        if lesson.example:
            conn.execute(text("""
                INSERT INTO examples VALUES (:document_id,:revision,:validation,:variant,
                                             :start_fen,:moves_uci,:claim)
            """), dict(data, validation=json.dumps(replay(lesson.example)), **data["example"]))
        index_lesson(conn, lesson)
    conn.execute(text("CREATE INDEX ON chunks USING gin(search_vector)"))
    if len(hits) != 224 or len(live) != 2 or any(len(v) != 100 for v in vectors.values()):
        raise ValueError("Unexpected corpus")
    splits = {"dev": set(), "test": set(), "lookup": set()}
    for q in questions():
        if q["target"]:
            key = q["target"], q["lang"]
            if key not in hits:
                raise ValueError(key)
            splits[q["split"]].add(games.get(key[0], key[0]))
    if splits["dev"] & splits["test"]:
        raise ValueError("Game leakage")
    return hits, live, vectors


def expand(conn):
    conn.execute(text("UPDATE releases SET release_id='study'"))
    conn.execute(text("UPDATE release_members SET release_id='study'"))
    original = "r.status='published'"
    if lexical.SEARCH.text.count(original) != 1:
        raise ValueError("Recheck lexical SQL")
    return text(lexical.SEARCH.text.replace(original,
                                           "r.status IN ('published','approved','validated')"))


def lookup(conn, request, candidate):
    if candidate is None:
        result = lexical.ranked(conn, request)
        result.check_request(request)
        return result.hits
    params = dict(parameters(request.query), domain=request.domain,
                  language=request.language, limit=request.top_k)
    rows = conn.execute(candidate, params).mappings().all()
    if not rows or rows[0]["release_id"] != "study":
        raise ValueError("No candidate index")
    return [Hit.model_validate({k: row[k] for k in Hit.model_fields})
            for row in rows if row["chunk_id"]]


class Vectors:
    def __init__(self, groups):
        self.encoder = Encoder()
        self.groups = groups
        self.embeddings = {
            lang: np.array([self.encoder.encode(h.title + " " + h.text, query=False)
                            for h in hits]) for lang, hits in groups.items()
        }

    def search(self, q):
        lang = q["lang"]
        scores = self.embeddings[lang] @ self.encoder.encode(q["query"], query=True)
        return [(self.groups[lang][i].concept_id, float(scores[i]))
                for i in np.argsort(-scores, kind="stable")[:POLICY["top_k"]]]
