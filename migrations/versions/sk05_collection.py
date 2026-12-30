"""Approved collectors and transactional manifests for out-of-database partitions."""
from alembic import op

revision = "sk05_collection"
down_revision = "sk02_corpus"


def upgrade():
    op.execute("""
        CREATE TABLE collectors (
            source_id text PRIMARY KEY REFERENCES sources,
            policy jsonb NOT NULL, next_request timestamptz,
            registered_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("""
        CREATE TABLE collections (
            batch_id text PRIMARY KEY, run_id text UNIQUE NOT NULL REFERENCES imports,
            source_id text NOT NULL REFERENCES collectors, size_bytes bigint NOT NULL,
            release_id text UNIQUE NOT NULL, finished_at timestamptz
        )
    """)
    op.execute("CREATE UNIQUE INDEX one_pending_collection ON collections(source_id) WHERE finished_at IS NULL")
    op.execute("""
        CREATE TABLE collection_rejects (
            batch_id text REFERENCES collections, row_no bigint CHECK (row_no>0),
            reason text NOT NULL, PRIMARY KEY(batch_id,row_no)
        )
    """)
    op.execute("""
        CREATE TABLE game_keys (
            source_id text REFERENCES collectors, digest text, batch_id text NOT NULL REFERENCES collections,
            PRIMARY KEY(source_id,digest)
        )
    """)
    op.execute("""
        CREATE TABLE game_parts (
            batch_id text REFERENCES collections, first_row bigint,
            game_count integer NOT NULL CHECK(game_count>0), digest text NOT NULL,
            PRIMARY KEY(batch_id,first_row)
        )
    """)


def downgrade():
    for table in ("game_parts", "game_keys", "collection_rejects", "collections", "collectors"):
        op.drop_table(table)
