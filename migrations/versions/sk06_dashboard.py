"""Private reviewer audit trail and collection schedules."""
from alembic import op

revision = "sk06_dashboard"
down_revision = "sk05_collection"


def upgrade():
    op.execute("""
        CREATE TABLE collection_schedules (
            source_id text PRIMARY KEY REFERENCES collectors,
            every_minutes integer NOT NULL CHECK (every_minutes BETWEEN 1 AND 525600),
            enabled boolean NOT NULL DEFAULT true,
            next_at timestamptz NOT NULL DEFAULT now(),
            last_at timestamptz, last_result text, last_batch text
        )
    """)
    op.execute("CREATE INDEX due_collections ON collection_schedules(next_at) WHERE enabled")
    op.execute("""
        CREATE TABLE review_events (
            event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            created_at timestamptz NOT NULL DEFAULT now(),
            actor text NOT NULL, action text NOT NULL, target text NOT NULL,
            reason text NOT NULL, result text
        )
    """)
    op.execute("CREATE INDEX batch_revision ON batch_items(document_id,revision)")


def downgrade():
    op.drop_index("batch_revision")
    op.drop_table("review_events")
    op.drop_table("collection_schedules")
