"""Shared analysis evidence for immutable bilingual revisions."""
from alembic import op

revision = "sk064i_puzzles"
down_revision = "sk064_feeds"


def upgrade():
    op.execute("""
        CREATE TABLE puzzle_evidence (
            batch_id text NOT NULL REFERENCES collections(batch_id),
            concept_id text PRIMARY KEY,
            en_doc text UNIQUE NOT NULL,
            vi_doc text UNIQUE NOT NULL,
            revision integer NOT NULL CHECK (revision = 2),
            evidence jsonb NOT NULL,
            FOREIGN KEY (en_doc, revision) REFERENCES revisions(document_id,revision),
            FOREIGN KEY (vi_doc, revision) REFERENCES revisions(document_id,revision)
        )
    """)
    op.execute("CREATE INDEX puzzle_batch ON puzzle_evidence(batch_id)")


def downgrade():
    op.drop_table("puzzle_evidence")
