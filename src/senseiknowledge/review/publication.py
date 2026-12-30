"""Bounded, all-or-nothing releases of explicitly approved teaching pairs."""
import hashlib
import json

from sqlalchemy import text

from senseiknowledge import review
from senseiknowledge.indexing import chunks
from senseiknowledge.ingest import Lesson, digest
from senseiknowledge.validation import replay


def verify(row):
    """Check stored evidence again before a revision enters the index."""
    lesson = Lesson.model_validate(row["payload"])
    encoded = json.dumps(row["payload"], sort_keys=True, ensure_ascii=False).encode()
    if (digest(encoded) != row["normalized_digest"] or lesson.domain != "chess"
            or any(getattr(lesson, k) != row[k] for k in (
                "document_id", "concept_id", "source_id", "language", "revision", "title"))
            or lesson.document_id != f"{lesson.concept_id}.{lesson.language}"
            or not lesson.example or not row["validation"] or len(list(chunks(lesson))) != 1
            or not all((row[k] or "").strip() for k in ("locator", "attribution", "permission_evidence"))):
        raise ValueError("unavailable")
    actual = replay(lesson.example)
    if (any(row[k] != v for k,v in lesson.example.model_dump().items())
            or any(actual[k] != row[k] for k in ("moves_san", "final_fen"))):
        raise ValueError("example_mismatch")
    return lesson


def editions(conn, concept):
    return conn.execute(text("""
        SELECT d.concept_id,d.language,r.document_id,r.revision,r.source_id,r.payload,
               r.normalized_digest,r.title,r.status,r.reviewer,r.reviewed_at,r.reason,r.locator,
               s.attribution,s.permission_evidence,s.expires_at,
               e.variant,e.start_fen,e.moves_uci,e.moves_san,e.claim,e.final_fen,e.validation
        FROM documents d
        JOIN LATERAL (SELECT * FROM revisions v WHERE v.document_id=d.document_id
                      ORDER BY revision DESC LIMIT 1) r ON true
        JOIN eligible_sources s USING(source_id)
        LEFT JOIN examples e ON e.document_id=r.document_id AND e.revision=r.revision
        WHERE d.concept_id=:concept AND d.domain='chess'
        ORDER BY d.language
    """), dict(concept=concept)).mappings().all()


def check_pair(conn, concept):
    pair = editions(conn, concept)
    if [r["language"] for r in pair] != ["en","vi"] or pair[0]["source_id"] != pair[1]["source_id"]:
        raise ValueError("validated_pair_required")
    en, vi = [verify(row) for row in pair]
    if en.example != vi.example:
        raise ValueError("example_mismatch")
    for row in pair:
        batches = conn.scalars(text("""
            SELECT batch_id FROM batch_items WHERE document_id=:document_id AND revision=:revision
        """), row).all()
        if not batches:
            raise ValueError("unavailable")
        for batch in batches:
            review.require_complete(conn, batch)
    return pair


def stamp(q, pair):
    fields = ("document_id","revision","normalized_digest","source_id","locator","attribution",
              "permission_evidence","expires_at","status","reviewer","reviewed_at","reason")
    values = [q["concept_id"], q["id"], *[[r[k] for k in fields] for r in pair]]
    return hashlib.sha256(json.dumps(values, default=str).encode()).hexdigest()


def plan(conn):
    summary = conn.execute(text("""
        SELECT count(*) AS tracked,
               count(*) FILTER (WHERE outcome='pending') AS pending,
               count(*) FILTER (WHERE priority AND outcome='pending') AS priority,
               count(*) FILTER (WHERE outcome='revise') AS revise,
               count(*) FILTER (WHERE outcome='ready' AND
                 'validated' IN (en_status,vi_status)) AS awaiting_approval
        FROM teaching_queue
    """)).mappings().one()
    candidates = conn.execute(text("""
        SELECT q.* FROM teaching_queue q JOIN eligible_sources s USING(source_id)
        WHERE q.outcome='ready' AND q.same_example AND q.en_status='approved'
          AND q.vi_status='approved' AND s.permission_evidence <> 'Demo-only'
        ORDER BY q.id LIMIT 100
    """)).mappings().all()
    items, blocked = [], []
    for q in candidates:
        try:
            pair = check_pair(conn, q["concept_id"])
        except ValueError:
            blocked.append(q["concept_id"])
            continue
        items.append(dict(concept=q["concept_id"], en=pair[0]["title"], vi=pair[1]["title"],
                          source=q["source_id"], en_revision=q["en_revision"], vi_revision=q["vi_revision"],
                          token=stamp(q, pair)))
    return dict(summary, items=items, blocked=blocked,
                active=conn.scalar(text("SELECT release_id FROM releases WHERE active")))


def publish(conn, active, selected):
    conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
    if conn.scalar(text("SELECT release_id FROM releases WHERE active")) != active:
        raise ValueError("stale_release")
    if not 1 <= len(selected) <= 100:
        raise ValueError("invalid_fields")
    payloads = []
    for concept, token in sorted(selected.items()):
        q = review.quality.case(conn, concept)
        if not q or q["outcome"] != "ready" or not q["same_example"]:
            raise ValueError("assessment_required")
        review.require_rights(conn, q["source_id"])
        pair = check_pair(conn, concept)
        if (token != stamp(q, pair) or pair[0]["permission_evidence"] == "Demo-only"
                or any(row["status"] != "approved" or not row["reviewer"]
                       or not row["reviewed_at"] or not row["reason"] for row in pair)):
            raise ValueError("stale_revision")
        payloads.extend(row["payload"] for row in pair)
    return review._publish_approved(conn, "teaching:" + str(len(selected)), payloads)
