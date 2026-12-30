"""Reviewer decisions belong to the exact EN/VI pair that was inspected."""
import json

from sqlalchemy import text


def case(conn, concept):
    return conn.execute(text("""
        SELECT q.* FROM teaching_queue q JOIN eligible_sources s USING(source_id)
        WHERE q.concept_id=:c
    """),dict(c=concept)).mappings().one_or_none()


def assess(conn, concept, en, vi, previous, reviewer, reason, checks):
    conn.execute(text("SELECT pg_advisory_xact_lock(2002)"))
    q = case(conn, concept)
    if not q or (en,vi,previous) != (q["en_revision"],q["vi_revision"],q["id"]):
        raise ValueError("stale_revision")
    if (not reason.strip() or not reviewer.strip() or set(checks) != {"accuracy","reasoning","transfer","translation"}
            or any(type(v) is not bool for v in checks.values())):
        raise ValueError("invalid_fields")
    if not {q["en_status"],q["vi_status"]} <= {"validated","approved","published"}:
        raise ValueError("validated_pair_required")
    outcome = "ready" if all(checks.values()) else "revise"
    if outcome == "ready" and not q["same_example"]:
        raise ValueError("example_mismatch")
    conn.execute(text("""
        INSERT INTO teaching_reviews(concept_id,en_revision,vi_revision,reviewer,reason,checks,outcome)
        VALUES (:c,:en,:vi,:actor,:reason,CAST(:checks AS jsonb),:outcome)
    """),dict(c=concept,en=en,vi=vi,actor=reviewer,reason=reason.strip(),
              checks=json.dumps(checks),outcome=outcome))
    return outcome


def require_ready(conn, doc, rev):
    row = conn.execute(text("""
        SELECT q.outcome,q.same_example,q.en_status,q.vi_status,
            CASE WHEN c.en_doc=:doc THEN q.en_revision ELSE q.vi_revision END AS current_revision
        FROM teaching_cases c LEFT JOIN teaching_queue q USING(concept_id)
        WHERE c.en_doc=:doc OR c.vi_doc=:doc
    """),dict(doc=doc)).first()
    if row and (row.current_revision != rev or row.outcome != "ready" or not row.same_example
                or not {row.en_status,row.vi_status} <= {"validated","approved","published"}):
        raise ValueError("assessment_required")
