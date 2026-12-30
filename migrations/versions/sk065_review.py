"""Teaching cases and revision-specific bilingual assessments."""
from alembic import op

revision = "sk065_review"
down_revision = "sk064i_puzzles"


def upgrade():
    op.execute("""
        CREATE TABLE teaching_cases (
            concept_id text PRIMARY KEY,
            source_id text NOT NULL REFERENCES sources,
            en_doc text NOT NULL UNIQUE,
            vi_doc text NOT NULL UNIQUE,
            base_revision integer NOT NULL,
            signals jsonb NOT NULL,
            priority boolean NOT NULL,
            FOREIGN KEY (en_doc, base_revision) REFERENCES revisions(document_id,revision),
            FOREIGN KEY (vi_doc, base_revision) REFERENCES revisions(document_id,revision)
        )
    """)
    op.execute("""
        CREATE TABLE teaching_reviews (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            concept_id text NOT NULL REFERENCES teaching_cases ON DELETE CASCADE,
            en_revision integer NOT NULL, vi_revision integer NOT NULL,
            reviewer text NOT NULL, reason text NOT NULL, checks jsonb NOT NULL,
            outcome text NOT NULL CHECK (outcome IN ('ready','revise')),
            assessed_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX teaching_history ON teaching_reviews(concept_id,en_revision,vi_revision,id DESC)")
    op.execute("""
        CREATE VIEW teaching_queue AS
        SELECT c.*, en.revision AS en_revision, vi.revision AS vi_revision,
               en.status AS en_status, vi.status AS vi_status,
               en.payload->'example'=vi.payload->'example' AS same_example,
               coalesce(a.outcome,'pending') AS outcome, a.reason,a.checks,a.reviewer,a.assessed_at,a.id
        FROM teaching_cases c
        JOIN LATERAL (SELECT revision,status,payload,source_id FROM revisions
             WHERE document_id=c.en_doc ORDER BY revision DESC LIMIT 1) en ON en.source_id=c.source_id
        JOIN LATERAL (SELECT revision,status,payload,source_id FROM revisions
             WHERE document_id=c.vi_doc ORDER BY revision DESC LIMIT 1) vi ON vi.source_id=c.source_id
        LEFT JOIN LATERAL (SELECT * FROM teaching_reviews r WHERE r.concept_id=c.concept_id
             AND r.en_revision=en.revision AND r.vi_revision=vi.revision ORDER BY id DESC LIMIT 1) a ON true
    """)


def downgrade():
    op.execute("DROP VIEW teaching_queue")
    op.drop_table("teaching_reviews")
    op.drop_table("teaching_cases")
