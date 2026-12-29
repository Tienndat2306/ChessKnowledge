"""Initial provenance, bilingual revisions and release membership."""
from alembic import op

revision = "sk01_foundation"
down_revision = None


def upgrade():
    op.execute("""
        CREATE TABLE sources (
            source_id text PRIMARY KEY, locator text NOT NULL, owner_name text NOT NULL,
            attribution text NOT NULL, permission_evidence text,
            permitted_uses jsonb NOT NULL DEFAULT '{}',
            expires_at timestamptz, revoked_at timestamptz
        )
    """)
    op.execute("""
        CREATE TABLE imports (
            run_id text PRIMARY KEY, source_id text NOT NULL REFERENCES sources,
            raw_digest text NOT NULL, parser_revision text NOT NULL,
            acquired_at timestamptz NOT NULL DEFAULT now(), stage text NOT NULL,
            counts jsonb NOT NULL DEFAULT '{}', checkpoint jsonb, rejection_reason text,
            UNIQUE (source_id, raw_digest, parser_revision)
        )
    """)
    op.execute("""
        CREATE TABLE documents (
            document_id text PRIMARY KEY, concept_id text NOT NULL,
            domain text NOT NULL CHECK (domain IN ('chess','xiangqi')),
            language text NOT NULL CHECK (language IN ('en','vi')),
            topic text NOT NULL, difficulty text NOT NULL,
            UNIQUE (concept_id, language), UNIQUE (document_id, language)
        )
    """)
    op.execute("CREATE INDEX documents_scope ON documents(domain, language, topic)")
    op.execute("""
        CREATE TABLE revisions (
            document_id text REFERENCES documents, revision integer CHECK (revision > 0),
            source_id text NOT NULL REFERENCES sources, locator text NOT NULL,
            title text NOT NULL, normalized_digest text NOT NULL,
            status text NOT NULL DEFAULT 'draft' CHECK (status IN
                ('draft','validated','approved','published','quarantined','withdrawn')),
            reviewer text, reviewed_at timestamptz, reason text,
            CHECK (status NOT IN ('approved','published') OR
                   (reviewer IS NOT NULL AND btrim(reviewer) <> '' AND reviewed_at IS NOT NULL)),
            PRIMARY KEY (document_id, revision)
        )
    """)
    op.execute("CREATE INDEX revisions_source ON revisions(source_id)")
    op.execute("""
        CREATE TABLE chunks (
            chunk_id text PRIMARY KEY, document_id text NOT NULL, revision integer NOT NULL,
            ordinal integer NOT NULL CHECK (ordinal >= 0), section_path text NOT NULL,
            body text NOT NULL, aliases text[] NOT NULL DEFAULT '{}',
            language text NOT NULL, token_count integer NOT NULL CHECK (token_count >= 0),
            FOREIGN KEY (document_id, language) REFERENCES documents(document_id, language),
            FOREIGN KEY (document_id, revision) REFERENCES revisions,
            UNIQUE (document_id, revision, ordinal)
        )
    """)
    op.execute("""
        CREATE TABLE examples (
            example_id text PRIMARY KEY, document_id text NOT NULL, revision integer NOT NULL,
            variant text NOT NULL, start_fen text NOT NULL, moves_uci text[] NOT NULL,
            moves_san text[], final_fen text, claim text NOT NULL, validation jsonb,
            FOREIGN KEY (document_id, revision) REFERENCES revisions
        )
    """)
    op.execute("""
        CREATE TABLE releases (
            release_id text PRIMARY KEY, strategy text NOT NULL DEFAULT 'lexical',
            search_config jsonb NOT NULL, manifest jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(), published_at timestamptz,
            active boolean NOT NULL DEFAULT false, CHECK (NOT active OR published_at IS NOT NULL)
        )
    """)
    op.execute("CREATE UNIQUE INDEX single_active_release ON releases(active) WHERE active")
    op.execute("""
        CREATE TABLE release_members (
            release_id text REFERENCES releases, document_id text, revision integer NOT NULL,
            PRIMARY KEY (release_id, document_id),
            FOREIGN KEY (document_id, revision) REFERENCES revisions
        )
    """)


def downgrade():
    for table in ("release_members", "releases", "examples", "chunks", "revisions",
                  "documents", "imports", "sources"):
        op.drop_table(table)
