"""Local originals, batch provenance, review and ranked text search."""
from alembic import op

revision = "sk02_corpus"
down_revision = "sk01_foundation"


def upgrade():
    op.execute("ALTER TABLE imports ADD COLUMN original bytea")
    op.execute("ALTER TABLE revisions ADD COLUMN payload jsonb")
    op.execute("""
        CREATE TABLE batch_items (
            batch_id text NOT NULL, filename text NOT NULL, run_id text NOT NULL REFERENCES imports,
            document_id text, revision integer,
            PRIMARY KEY (batch_id, filename),
            UNIQUE (batch_id, document_id),
            FOREIGN KEY (document_id, revision) REFERENCES revisions MATCH FULL
        )
    """)
    op.execute("ALTER TABLE chunks ADD COLUMN keywords text[] NOT NULL DEFAULT '{}'")
    op.execute("ALTER TABLE chunks ADD COLUMN search_vector tsvector")
    op.execute("CREATE INDEX chunks_lexical ON chunks USING gin(search_vector)")
    op.execute("CREATE UNIQUE INDEX example_revision ON examples(document_id, revision)")
    op.execute("""
        CREATE VIEW eligible_sources AS
        SELECT * FROM sources WHERE revoked_at IS NULL
          AND (expires_at IS NULL OR expires_at > statement_timestamp())
          AND btrim(permission_evidence) <> ''
          AND permitted_uses @> '{"storage": true, "display": true}'::jsonb
    """)


def downgrade():
    op.execute("DROP VIEW eligible_sources")
    op.drop_index("example_revision")
    op.drop_column("chunks", "search_vector")
    op.drop_column("chunks", "keywords")
    op.drop_table("batch_items")
    op.drop_column("revisions", "payload")
    op.drop_column("imports", "original")
