"""Disposable E5 + exact pgvector cosine search. Never installed in the production image."""
import json
import time

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from senseiknowledge.contracts import Hit, Result
from senseiknowledge.retrieval.lexical import ranked, search
from .model import Encoder


def fuse(lexical, vector, limit, k):
    scores, choices = {}, {}
    for hits in (lexical, vector):
        seen = set()
        for hit in hits:
            key = hit.concept_id
            if key in seen:
                continue
            seen.add(key)
            choices.setdefault(key, hit)
            scores[key] = scores.get(key, 0) + 1 / (k + len(seen))
    # Stable ties prefer the lexical list. Return the exact passage used for the ID.
    return [choices[key] for key in sorted(scores, key=scores.get, reverse=True)[:limit]]


INDEX = text("""
    SELECT c.chunk_id,r.title,c.body FROM chunks c
    JOIN release_members m USING(document_id,revision)
    JOIN revisions r USING(document_id,revision)
    JOIN eligible_sources s USING(source_id)
    WHERE m.release_id=:release AND r.status='published'
      AND s.permitted_uses @> '{"embedding": true}'
    ORDER BY c.chunk_id
""")

MATCH = text("""
    SELECT c.chunk_id,d.concept_id,c.revision,d.domain,d.language,r.title,c.body AS text,
           s.source_id,s.attribution,
           CASE WHEN e.validation IS NOT NULL AND d.domain='chess' THEN
             jsonb_build_object('variant',e.variant,'start_fen',e.start_fen,
                                'moves_uci',e.moves_uci,'claim',e.claim)
           END AS example,
           1 - (v.embedding <=> CAST(:query AS vector)) AS score
    FROM eval_embeddings v JOIN chunks c USING(chunk_id)
    JOIN release_members m USING(document_id,revision)
    JOIN releases l USING(release_id)
    JOIN documents d USING(document_id)
    JOIN revisions r USING(document_id,revision)
    JOIN eligible_sources s USING(source_id)
    LEFT JOIN examples e USING(document_id,revision)
    WHERE l.active AND l.release_id=:release AND r.status='published'
      AND s.permitted_uses @> '{"embedding": true}'
      AND d.domain=:domain AND d.language=:language
      AND v.model_revision=:model AND v.preprocessing_revision=:pre
    ORDER BY score DESC,c.chunk_id LIMIT 12
""")


class Hybrid:
    def __init__(self, engine, release, protocol, *, bge=False):
        self.release = release
        self.protocol = protocol
        self.threshold = 1.0
        t0 = time.perf_counter()
        self.encoder = Encoder(bge=bge)
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            conn.execute(text(f"""
                CREATE TABLE eval_embeddings (
                    chunk_id text REFERENCES chunks, model_revision text, preprocessing_revision text,
                    embedding vector({self.encoder.dimension}) NOT NULL,
                    PRIMARY KEY (chunk_id, model_revision, preprocessing_revision)
                )
            """))
            records = conn.execute(INDEX, dict(release=release)).all()
            if not records:
                raise ValueError("No eligible chunks")
            for item in records:
                vector = self.encoder.encode(item.title + "\n" + item.body, query=False)
                conn.execute(text("""
                    INSERT INTO eval_embeddings VALUES (:id,:model,:pre,CAST(:value AS vector))
                """), dict(id=item.chunk_id, model=self.encoder.revision, pre=self.encoder.preprocess,
                           value=json.dumps(vector)))
            self.stats = dict(chunks=len(records), build_ms=round((time.perf_counter()-t0)*1000,2),
                              bytes=conn.scalar(text("SELECT pg_total_relation_size('eval_embeddings')")),
                              pgvector=conn.scalar(text("SELECT extversion FROM pg_extension WHERE extname='vector'")))
        self.engine = engine

    def candidates(self, engine, query):
        encoded = self.encoder.encode(query.query, query=True)
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as conn:
            lexical = ranked(conn, query)
            if not lexical or lexical.release_id != self.release:
                return lexical, None
            rows = conn.execute(MATCH, dict(release=self.release, query=json.dumps(encoded),
                                           model=self.encoder.revision, pre=self.encoder.preprocess, domain=query.domain,
                                           language=query.language)).mappings().all()
            pairs = [(row["score"], Hit.model_validate({key: value for key, value in row.items()
                       if key in Hit.model_fields and value is not None})) for row in rows]
            return lexical, pairs

    def combine(self, query, lexical, pairs, threshold):
        if pairs is None:
            return lexical
        candidates = [hit for score, hit in pairs if score >= threshold]
        # A short alias alone can match an unrelated question about the same
        # broad subject. Abstain when no semantic candidate clears the gate.
        hits = fuse(lexical.hits, candidates, query.top_k, self.protocol["rrf_k"]) if candidates else []
        return Result(schema_version="1.0", request_id=query.request_id, release_id=self.release,
                      status="ok" if hits else "no_match", strategy="hybrid", hits=hits)

    def calibrate(self, queries, targets):
        data = [(q, *self.candidates(self.engine, q)) for q in queries]
        scores = []
        for threshold in self.protocol["vector_thresholds"]:
            results = [self.combine(*item, threshold) for item in data]
            ids = [[h.concept_id for h in r.hits] for r in results]
            scores.append(dict(threshold=threshold,
                recall=sum(t in r for t,r in zip(targets,ids) if t),
                first=sum(r[:1]==[t] for t,r in zip(targets,ids) if t),
                false_positives=sum(bool(r) for t,r in zip(targets,ids) if not t)))
        valid = [s for s in scores if not s["false_positives"]]
        if valid:
            self.threshold = max(valid, key=lambda s:(s["recall"],s["first"],s["threshold"]))["threshold"]
        return dict(scores=scores, selected=self.threshold, index=self.stats,
                    policy="semantic gate, then RRF with stable lexical ties")

    def __call__(self, engine, query):
        try:
            return self.combine(query, *self.candidates(engine, query), self.threshold)
        except (SQLAlchemyError, RuntimeError, OSError, ValueError):
            return search(engine, query)
