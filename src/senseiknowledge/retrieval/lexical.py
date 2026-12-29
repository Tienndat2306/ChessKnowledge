"""One statement selects the active release and checks current rights."""
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from senseiknowledge.contracts import Hit, Lookup, Result
from senseiknowledge.indexing import CONFIG, fold

STOP = set("a an of to the in is can i how do against what and my for me con em thay cho ve "
           "trong co the mot nhung la nao toi o va hay gi duoc khong hoc muon".split())

SEARCH = text("""
    SELECT active.release_id, best.*
    FROM (
        SELECT release_id FROM releases
        WHERE active AND strategy='lexical' AND published_at IS NOT NULL
          AND EXISTS (SELECT 1 FROM release_members JOIN chunks USING(document_id,revision)
                      WHERE release_id=releases.release_id AND search_vector IS NOT NULL)
    ) active
    LEFT JOIN LATERAL (
        SELECT DISTINCT ON (d.concept_id)
            c.chunk_id,d.concept_id,c.revision,d.domain,d.language,r.title,c.body AS text,
            s.source_id,s.attribution,
            CASE WHEN e.validation IS NOT NULL AND d.domain='chess' THEN
                jsonb_build_object('variant',e.variant,'start_fen',e.start_fen,
                                   'moves_uci',e.moves_uci,'claim',e.claim)
            END AS example,
            ts_rank_cd(c.search_vector,to_tsquery('simple',:query)) +
                CASE WHEN flags.exact THEN :bonus ELSE 0 END AS score
        FROM release_members m
        JOIN revisions r USING(document_id,revision)
        JOIN documents d USING(document_id)
        JOIN chunks c USING(document_id,revision)
        JOIN eligible_sources s USING(source_id)
        LEFT JOIN examples e USING(document_id,revision)
        CROSS JOIN LATERAL (
            SELECT EXISTS (SELECT 1 FROM unnest(c.keywords) AS k
                WHERE strpos(:phrase, ' ' || k || ' ')>0) AS exact
        ) flags
        WHERE m.release_id=active.release_id AND r.status='published'
          AND d.domain=:domain AND d.language=:language
          AND c.search_vector @@ to_tsquery('simple',:query)
          AND (flags.exact OR
               (:two_terms AND c.search_vector @@ phraseto_tsquery('simple',:phrase)) OR
               (SELECT count(*) FROM unnest(CAST(:terms AS text[])) AS t
                WHERE t=ANY(tsvector_to_array(c.search_vector))) >= :minimum)
        ORDER BY d.concept_id,score DESC,c.ordinal
    ) best ON true
    ORDER BY best.score DESC,best.chunk_id LIMIT :limit
""")


def ranked(conn, lookup: Lookup):
    phrase = fold(lookup.query)
    terms = sorted(set(phrase.split()) - STOP)
    params = dict(phrase=f" {phrase} ", terms=terms, query=" | ".join(terms),
                  domain=lookup.domain, language=lookup.language, limit=lookup.top_k,
                  minimum=CONFIG["min_terms"], bonus=CONFIG["exact_bonus"], two_terms=len(terms) == 2)
    rows = conn.execute(SEARCH, params).mappings().all()
    if not rows:
        return None
    hits = [Hit.model_validate({k: v for k, v in row.items()
                                if k in Hit.model_fields and v is not None})
            for row in rows if row["chunk_id"]]
    return Result(schema_version="1.0", request_id=lookup.request_id,
                  release_id=rows[0]["release_id"], strategy="lexical",
                  status="ok" if hits else "no_match", hits=hits)


def search(engine, lookup: Lookup):
    try:
        with engine.connect() as conn:
            return ranked(conn, lookup)
    except (SQLAlchemyError, ValueError):
        return None
