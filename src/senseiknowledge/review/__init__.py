"""State transitions share the caller's transaction."""
import json
import re
from uuid import uuid4

from sqlalchemy import text

from senseiknowledge.indexing import CONFIG, chunks, fold
from senseiknowledge.ingest import Lesson
from senseiknowledge.validation import replay
from .quality import require_ready


def grant(conn, source, evidence, expires=None):
    if evidence.strip().lower() in {"", "unknown", "none", "pending", "tbd"}:
        raise ValueError("Permission evidence required")
    if not conn.scalar(text("""
        UPDATE sources SET permission_evidence=:evidence, expires_at=:expires,
            permitted_uses=permitted_uses || '{"display": true}'::jsonb
        WHERE source_id=:source AND revoked_at IS NULL AND permission_evidence IS NULL
          AND (CAST(:expires AS timestamptz) IS NULL OR CAST(:expires AS timestamptz)>now())
        RETURNING source_id
    """), dict(source=source, evidence=evidence, expires=expires)):
        raise ValueError("Unknown source, existing grant or invalid expiry")
    return source


def revoke(conn, source):
    conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
    if not conn.scalar(text("""
        UPDATE sources SET revoked_at=now() WHERE source_id=:source AND revoked_at IS NULL
        RETURNING source_id
    """), dict(source=source)):
        raise ValueError("Unknown or revoked source")
    params = dict(source=source)
    # Preserve the audit identifiers and a readable empty release (v1 no_match).
    conn.execute(text("""
        UPDATE chunks c SET search_vector=''::tsvector, keywords='{}'
        FROM revisions r WHERE (c.document_id,c.revision)=(r.document_id,r.revision)
        AND r.source_id=:source
    """), params)
    if conn.scalar(text("SELECT to_regclass('public.eval_embeddings') IS NOT NULL")):
        conn.execute(text("""
            DELETE FROM public.eval_embeddings v USING chunks c, revisions r
            WHERE v.chunk_id=c.chunk_id AND (c.document_id,c.revision)=(r.document_id,r.revision)
            AND r.source_id=:source
        """), params)
    conn.execute(text("""
        UPDATE imports i SET stage='retired' FROM collections c
        WHERE c.run_id=i.run_id AND c.source_id=:source
    """), params)
    conn.execute(text("DELETE FROM game_keys WHERE source_id=:source"), params)
    conn.execute(text("DELETE FROM teaching_cases WHERE source_id=:source"), params)
    conn.execute(text("""
        DELETE FROM puzzle_evidence p USING collections c
        WHERE p.batch_id=c.batch_id AND c.source_id=:source
    """), params)
    conn.execute(text("""
        DELETE FROM game_parts p USING collections c
        WHERE p.batch_id=c.batch_id AND c.source_id=:source
    """), params)
    if conn.scalar(text("""
        SELECT 1 FROM releases JOIN release_members USING(release_id)
        JOIN revisions USING(document_id,revision) WHERE active AND source_id=:source LIMIT 1
    """), params):
        remaining = active_members(conn)
        if remaining:
            snapshot(conn, "revoke:" + source, remaining)
    return source


def batch_rows(conn, batch, *, only=None):
    require_complete(conn, batch)
    rows = conn.execute(text("""
        SELECT b.filename,b.document_id,b.revision,i.rejection_reason,
               coalesce(r.status,i.stage) AS status,r.reason,i.source_id,i.raw_digest,
               i.run_id,i.parser_revision,i.acquired_at,r.normalized_digest,r.reviewed_at,
               r.payload,r.locator,s.attribution,s.permission_evidence,r.reviewer,
               e.moves_san,e.final_fen,e.validation
        FROM batch_items b JOIN imports i USING(run_id)
        JOIN sources s ON s.source_id=i.source_id
        LEFT JOIN revisions r ON (r.document_id,r.revision)=(b.document_id,b.revision)
        LEFT JOIN examples e ON (e.document_id,e.revision)=(b.document_id,b.revision)
        WHERE b.batch_id=:batch AND (:all_rows OR (b.document_id=:doc AND b.revision=:revision))
        ORDER BY b.filename
    """), dict(batch=batch, all_rows=only is None, doc=only and only[0],
               revision=only and only[1])).mappings().all()
    if not rows:
        raise ValueError("Unknown batch")
    return [dict(row) for row in rows]


def require_rights(conn, source):
    if not conn.scalar(text("SELECT true FROM eligible_sources WHERE source_id=:source FOR SHARE"),
                       dict(source=source)):
        raise ValueError("missing_rights")


def review_hints(conn, row):
    """Flag possible mismatches for the reviewer, without changing the submitted language."""
    lesson = row["payload"]
    words = set(fold(lesson["text"]).split())
    scores = {
        "en": len(words.intersection("the a is are against white black move and can this".split())),
        "vi": len(words.intersection("den trang nuoc the va khai quan ben chieu het mot".split())),
    }
    hint = max(scores, key=scores.get) if abs(scores["vi"] - scores["en"]) >= 2 else "uncertain"
    similar = []
    # Stream candidates on the worker only. Never send another source's text to the API.
    candidates = conn.execute(text("""
        SELECT r.document_id,r.revision,r.payload->>'text' AS body
        FROM revisions r JOIN documents d USING(document_id)
        JOIN eligible_sources s USING(source_id)
        WHERE d.language=:language AND d.domain=:domain AND r.document_id<>:document_id
          AND r.status IN ('validated','approved','published') AND r.payload IS NOT NULL
        ORDER BY r.document_id,r.revision DESC
    """), lesson, execution_options={"stream_results": True})
    with candidates:
        for candidate in candidates:
            other = set(fold(candidate.body).split())
            if words and len(words & other) >= 0.8 * len(words | other):
                similar.append(f"{candidate.document_id}.r{candidate.revision}")
                if len(similar) >= 5:
                    break
    return {"language_hint": hint, "check_for_duplicates": similar}


def check(conn, lesson, attribution):
    require_rights(conn, lesson.source_id)
    content = " ".join([lesson.title, lesson.text, attribution, *lesson.aliases])
    if re.search(r"<[^>]+>|javascript:|ignore (?:all )?(?:previous|prior) instructions|"
                 r"system prompt|bỏ qua (?:mọi |các )?chỉ dẫn|\x60{3}", content, re.I):
        raise ValueError("unsafe_content")
    list(chunks(lesson))
    if lesson.example:
        if lesson.domain != "chess":
            raise ValueError("unsupported_domain_example")
        record = replay(lesson.example)
        conn.execute(text("""
            INSERT INTO examples(example_id,document_id,revision,variant,start_fen,moves_uci,
                                 moves_san,final_fen,claim,validation)
            VALUES (:id,:document_id,:revision,:variant,:start_fen,:moves_uci,
                    :moves_san,:final_fen,:claim,CAST(:record AS jsonb))
        """), dict(lesson.model_dump(), **lesson.example.model_dump(), **record,
                   record=json.dumps(record), id=f"{lesson.document_id}.r{lesson.revision}.e01"))


def validate(conn, batch, *, only=None):
    conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
    for row in batch_rows(conn, batch, only=only):
        if row["status"] != "draft" and not (
                row["status"] == "quarantined" and row["reason"] == "missing_rights"):
            continue
        lesson = Lesson.model_validate(row["payload"])
        reason = None
        try:
            check(conn, lesson, row["attribution"])
        except ValueError as exc:
            reason = str(exc) if re.fullmatch("[a-z_]+", str(exc)) else "invalid_example"
        conn.execute(text("""
            UPDATE revisions SET status=:state,reason=:reason
            WHERE document_id=:doc AND revision=:rev AND
                  (status='draft' OR (status='quarantined' AND reason='missing_rights'))
        """), dict(doc=lesson.document_id, rev=lesson.revision,
                   state="quarantined" if reason else "validated", reason=reason))
    return {r["filename"]: r["rejection_reason"] or (r["reason"] if r["status"] == "quarantined" else r["status"])
            for r in batch_rows(conn, batch, only=only)}


def decide(conn, document, revision, reviewer, decision, reason):
    if decision == "approved":
        conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
        require_ready(conn, document, revision)
    if not reviewer.strip() or not reason.strip() or decision not in ("approved", "quarantined"):
        raise ValueError("Reviewer, decision and reason required")
    if not conn.scalar(text("""
        UPDATE revisions SET reviewer=:reviewer,reviewed_at=now(),reason=:reason,status=:decision
        WHERE document_id=:doc AND revision=:rev AND status='validated'
        AND (:decision='quarantined' OR source_id IN (SELECT source_id FROM eligible_sources))
        RETURNING document_id
    """), dict(doc=document, rev=revision, reviewer=reviewer, decision=decision, reason=reason)):
        raise ValueError("Not validated or rights unavailable")


def withdraw(conn, doc, rev, reason):
    if not reason.strip() or not conn.scalar(text("""
        UPDATE revisions SET status='withdrawn',reason=:reason
        WHERE document_id=:doc AND revision=:rev AND status<>'withdrawn' RETURNING document_id
    """), dict(doc=doc, rev=rev, reason=reason)):
        raise ValueError("Provide an existing revision and withdrawal reason")
    return doc


def index_lesson(conn, lesson):
    for item in chunks(lesson):
        conn.execute(text("""
            INSERT INTO chunks(chunk_id,document_id,revision,ordinal,section_path,body,aliases,
                               language,token_count,keywords,search_vector)
            VALUES (:chunk_id,:doc,:rev,:ordinal,:section,:body,:aliases,:lang,:tokens,:keywords,
                    setweight(to_tsvector('simple',:names),'A') ||
                    setweight(to_tsvector('simple',:folded),'B'))
        """), dict(item, doc=lesson.document_id, rev=lesson.revision, section=lesson.title,
                   lang=lesson.language))


def activate(conn, release):
    conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
    if not conn.scalar(text("""
        SELECT 1 FROM release_members m JOIN revisions r USING(document_id,revision)
        JOIN eligible_sources s USING(source_id) JOIN chunks c USING(document_id,revision)
        WHERE m.release_id=:id AND r.status='published' AND c.search_vector IS NOT NULL
        LIMIT 1
    """), dict(id=release)):
        raise ValueError("No eligible indexed members")
    conn.execute(text("UPDATE releases SET active=false WHERE active"))
    conn.execute(text("UPDATE releases SET active=true WHERE release_id=:id"), dict(id=release))
    return release


def require_complete(conn, batch):
    if conn.scalar(text("""
        SELECT 1 FROM collections JOIN imports USING(run_id) WHERE batch_id=:batch AND stage<>'complete'
    """), dict(batch=batch)):
        raise ValueError("Collection incomplete or retired")


def active_members(conn):
    return dict(conn.execute(text("""
        SELECT m.document_id,m.revision FROM releases l JOIN release_members m USING(release_id)
        JOIN revisions r USING(document_id,revision) JOIN eligible_sources s USING(source_id)
        WHERE l.active AND r.status='published'
    """)).all())


def publish(conn, batch, *, only=None):
    conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
    require_complete(conn, batch)
    approved = conn.execute(text("""
        SELECT r.payload FROM revisions r JOIN batch_items b USING(document_id,revision)
        WHERE b.batch_id=:batch AND r.status='approved'
        AND (:all_rows OR (r.document_id=:doc AND r.revision=:revision))
        ORDER BY r.document_id FOR UPDATE OF r
    """), dict(batch=batch, all_rows=only is None, doc=only and only[0],
               revision=only and only[1])).scalars().all()
    return _publish_approved(conn, batch, approved)


def publish_pair(conn, pair, concept):
    conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
    approved = conn.execute(text("""
        SELECT r.payload FROM revisions r JOIN documents d USING(document_id)
        WHERE d.concept_id=:concept AND r.status='approved'
          AND (r.document_id,r.revision) IN ((:doc1,:rev1),(:doc2,:rev2))
        ORDER BY r.document_id FOR UPDATE OF r
    """), dict(concept=concept, doc1=pair[0][0], rev1=pair[0][1],
               doc2=pair[1][0], rev2=pair[1][1])).scalars().all()
    if len(approved) != 2 or {p["language"] for p in approved} != {"en", "vi"}:
        raise ValueError("stale_revision")
    return _publish_approved(conn, "pair:" + concept, approved)


def _publish_approved(conn, batch, approved):
    members = active_members(conn)
    if not approved:
        raise ValueError("No newly approved revisions in this batch")
    for payload in approved:
        lesson = Lesson.model_validate(payload)
        require_ready(conn, lesson.document_id, lesson.revision)
        require_rights(conn, lesson.source_id)
        if lesson.revision < members.get(lesson.document_id, 0):
            raise ValueError("Older revision cannot replace an active revision")
        index_lesson(conn, lesson)
        conn.execute(text("""
            UPDATE revisions SET status='published' WHERE document_id=:doc AND revision=:rev
        """), dict(doc=lesson.document_id, rev=lesson.revision))
        members[lesson.document_id] = lesson.revision
    return snapshot(conn, batch, members)


def snapshot(conn, batch, members):
    release = "lex-" + uuid4().hex
    conn.execute(text("""
        INSERT INTO releases(release_id,search_config,manifest,published_at)
        VALUES (:id,CAST(:config AS jsonb),CAST(:manifest AS jsonb),now())
    """), dict(id=release, config=json.dumps(CONFIG),
               manifest=json.dumps({"batch": batch, "members": members})))
    conn.execute(text("INSERT INTO release_members VALUES (:id,:doc,:rev)"),
                 [dict(id=release, doc=doc, rev=rev) for doc, rev in members.items()])
    # Freeze provenance for inherited members too. Current rights are always
    # rechecked from sources, never inferred from this historical snapshot.
    conn.execute(text("""
        UPDATE releases SET manifest = manifest || jsonb_build_object('provenance', (
            SELECT jsonb_object_agg(r.document_id, jsonb_build_object(
                'source_id',r.source_id,'locator',r.locator,'digest',r.normalized_digest,
                'reviewed_at',r.reviewed_at,'attribution',s.attribution))
            FROM release_members m JOIN revisions r USING(document_id,revision)
            JOIN sources s USING(source_id) WHERE m.release_id=:id
        )) WHERE release_id=:id
    """), dict(id=release))
    return activate(conn, release)
