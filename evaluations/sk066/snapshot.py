"""Read the public demo lessons in one snapshot. Never export account or collector data."""
import hashlib
import json
import sys

from sqlalchemy import create_engine, text

from senseiknowledge.settings import database_url


def capture():
    db = create_engine(database_url(), isolation_level="REPEATABLE READ")
    with db.begin() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SET LOCAL statement_timeout='10s'"))
        active = conn.scalar(text("SELECT release_id FROM releases WHERE active"))
        data = conn.execute(text("""
            SELECT r.payload, r.status, r.normalized_digest, s.attribution,
                s.permitted_uses @> '{"embedding": true}' AS embedding,
                p.evidence->'meta'->>'game' AS game,
                m.document_id IS NOT NULL AND r.status='published' AS live
            FROM revisions r JOIN documents d USING(document_id)
            JOIN eligible_sources s USING(source_id)
            LEFT JOIN puzzle_evidence p USING(concept_id)
            LEFT JOIN release_members m ON m.document_id=r.document_id AND m.revision=r.revision
               AND m.release_id=:active
            WHERE d.domain='chess' AND r.status IN ('approved','published','validated')
              AND (s.source_id IN ('original.openings','original.foundations','wikipedia.fork',
                                    'wikipedia.pin','wikibooks.skewer')
                   OR (s.source_id='feed-5d6ad4af' AND p.batch_id='job-3483af95ba145352868bb40fdec5d9e7'))
              AND NOT EXISTS (SELECT 1 FROM revisions v WHERE v.document_id=r.document_id
                              AND v.revision>r.revision)
            ORDER BY r.document_id
        """),dict(active=active)).mappings()
        rows = [dict(r) for r in data]
        for row in rows:
            if hashlib.sha256(json.dumps(row["payload"],ensure_ascii=False,sort_keys=True).encode()).hexdigest()!=row["normalized_digest"]:
                raise ValueError("digest_mismatch")
        if not active or not rows or sum(r["live"] for r in rows)!=conn.scalar(text("""
            SELECT count(*) FROM release_members WHERE release_id=:a
        """),dict(a=active)):
            raise ValueError("unexpected_active_members")
        return dict(active=active,rows=rows)


if __name__=="__main__":
    value = json.dumps(capture(),sort_keys=True,separators=(",",":")).encode()
    if "--digest" in sys.argv:
        print(hashlib.sha256(value).hexdigest())
    else:
        sys.stdout.buffer.write(value)
