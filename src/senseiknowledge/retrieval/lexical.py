"""One statement selects the active release and checks current rights."""
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from senseiknowledge.contracts import Hit, Lookup, Result
from senseiknowledge.retrieval.query import parameters

SEARCH = text(r"""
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
            flags.supported, bool_or(flags.supported) OVER () AS has_support,
            lower(r.title) = ANY(CAST(:titles AS text[])) AS title_match,
            flags.exact,
            EXISTS (SELECT 1 FROM unnest(CAST(:labels AS text[])) AS topic
                    WHERE ts_filter(c.search_vector, '{B}') @@ phraseto_tsquery('simple', topic))
                AS body_match,
            ts_rank_cd(c.search_vector,to_tsquery('simple',:query)) AS score
        FROM release_members m
        JOIN revisions r USING(document_id,revision)
        JOIN documents d USING(document_id)
        JOIN chunks c USING(document_id,revision)
        JOIN eligible_sources s USING(source_id)
        LEFT JOIN examples e USING(document_id,revision)
        CROSS JOIN LATERAL (
            SELECT CASE WHEN :alternative THEN lower(c.body)
                        ELSE regexp_replace(lower(c.body),'\n\n(alternative|biến khác) ·.*$', '')
                   END AS main
        ) passage
        CROSS JOIN LATERAL (
            SELECT CASE WHEN :named THEN c.keywords && CAST(:labels AS text[])
                        ELSE EXISTS (SELECT 1 FROM unnest(c.keywords) AS k
                              WHERE strpos(:phrase, ' ' || k || ' ')>0
                                AND k NOT IN ('draw','hoa co','defense','phong thu'))
                   END AS exact,
                   coalesce(jsonb_exists(r.payload->'intents', :intent), false) AS supported
        ) flags
        WHERE m.release_id=active.release_id AND r.status='published'
          AND d.domain=:domain AND d.language=:language
          AND :allowed AND c.search_vector @@ to_tsquery('simple',:query)
          AND (:puzzle = '' OR (d.concept_id=:puzzle_concept AND :puzzle = ANY(c.aliases)))
          AND (:promotion = '' OR passage.main ~ :promotion)
          AND (NOT :theory OR r.payload->'intents' IS NULL
               OR jsonb_exists(r.payload->'intents','definition'))
          AND (cardinality(CAST(:moves AS text[])) = 0 OR
               CAST(:moves AS text[]) <@ regexp_split_to_array(passage.main, '[^a-z0-9]+'))
          AND (cardinality(CAST(:squares AS text[])) = 0 OR
               CAST(:squares AS text[]) <@ ARRAY(
                 SELECT m[1] FROM regexp_matches(passage.main,
                     '\m(?:[kqrbn]?[a-h1-8]?x?)?([a-h][1-8])\M','g') AS m))
          AND (:puzzle <> '' OR flags.exact OR (NOT :named AND (
                (:two_terms AND c.search_vector @@ phraseto_tsquery('simple',:phrase)) OR
                (SELECT count(*) FROM unnest(CAST(:terms AS text[])) AS t
                 WHERE t=ANY(tsvector_to_array(c.search_vector))) >= :minimum)))
          AND (:intent = '' OR flags.supported OR
               (r.payload->'intents' IS NULL AND (
                    :legacy OR (:intent = 'example' AND e.validation IS NOT NULL AND d.domain='chess'))))
        ORDER BY d.concept_id,body_match DESC,score DESC,c.ordinal
    ) best ON best.supported = best.has_support
    ORDER BY best.title_match DESC,best.exact DESC,best.score DESC,best.chunk_id LIMIT :limit
""")


def rank_rows(conn, lookup: Lookup):
    params = dict(parameters(lookup.query), domain=lookup.domain,
                  language=lookup.language, limit=lookup.top_k)
    rows = conn.execute(SEARCH, params).mappings().all()
    return params, rows


def ranked(conn, lookup: Lookup):
    _, rows = rank_rows(conn, lookup)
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
