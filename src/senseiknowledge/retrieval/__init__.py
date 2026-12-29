from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError


def active_release(engine: Engine) -> str | None:
    # SK-01 has no publisher. A future publisher must stage a readable index
    # and switch the pointer in a single transaction.
    try:
        with engine.connect() as conn:
            return conn.scalar(text("""
                SELECT r.release_id FROM releases r
                JOIN release_members m USING (release_id)
                JOIN chunks c USING (document_id, revision)
                WHERE r.active AND r.strategy = 'lexical'
                  AND r.published_at IS NOT NULL
                LIMIT 1
            """))
    except SQLAlchemyError:
        return None
