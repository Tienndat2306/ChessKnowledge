"""One-shot jobs and persistent per-host request spacing."""
from alembic import op

revision = "sk064_feeds"
down_revision = "sk06_dashboard"


def upgrade():
    op.execute("ALTER TABLE collection_schedules ADD COLUMN once_only boolean NOT NULL DEFAULT false")
    op.execute("""
        CREATE TABLE collection_hosts (
            hostname text PRIMARY KEY,
            next_request timestamptz NOT NULL
        )
    """)


def downgrade():
    op.drop_table("collection_hosts")
    op.execute("ALTER TABLE collection_schedules DROP COLUMN once_only")
