import os
import secrets
import uuid

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from conftest import ROOT, fixture
from senseiknowledge.api import create_app
from senseiknowledge.settings import database_url


@pytest.mark.skipif(os.getenv("SK_TEST_POSTGRES") != "1", reason="Requires disposable PostgreSQL 16")
def test_clean_database(monkeypatch):
    name = "sk_test_" + uuid.uuid4().hex
    admin = create_engine(database_url(), isolation_level="AUTOCOMMIT")
    config = Config(str(ROOT / "alembic.ini"))
    with admin.connect() as connection:
        assert connection.dialect.server_version_info[0] == 16
        connection.execute(text(f"CREATE DATABASE {name}"))
        try:
            monkeypatch.setenv("SK_DB_NAME", name)
            monkeypatch.setenv("SK_READ_TOKEN", secrets.token_hex(32))
            command.upgrade(config, "head")
            db = create_engine(database_url())
            try:
                assert set(inspect(db).get_table_names()) == {
                    "alembic_version", "sources", "imports", "documents", "revisions",
                    "chunks", "examples", "releases", "release_members",
                }
                with db.connect() as conn:
                    assert conn.scalar(text("SELECT version_num FROM alembic_version")) == "sk01_foundation"
                with TestClient(create_app()) as client:
                    assert client.get("/health/live").status_code == 200
                    assert client.post("/v1/retrieve", json=fixture("request")).status_code == 401
                    assert client.get("/health/ready").status_code == 503
                    response = client.post("/v1/retrieve", json=fixture("request"),
                                           headers={"Authorization": "Bearer " + os.environ["SK_READ_TOKEN"]})
                    assert response.status_code == 503 and response.json() == fixture("not_ready")
                    # Prove the API can actually read the schema. A broken query
                    # would otherwise give the same 503 as an empty installation.
                    with db.begin() as conn:
                        for statement in (
                            "INSERT INTO sources(source_id, locator, owner_name, attribution) "
                            "VALUES ('src', 'test', 'test', 'test')",
                            "INSERT INTO documents VALUES "
                            "('doc', 'concept', 'chess', 'vi', 'opening', 'beginner')",
                            "INSERT INTO revisions(document_id, revision, source_id, locator, title, "
                            "normalized_digest, status, reviewer, reviewed_at) VALUES "
                            "('doc', 1, 'src', 'test', 'Test', 'digest', 'published', 'test', now())",
                            "INSERT INTO chunks(chunk_id, document_id, revision, ordinal, section_path, "
                            "body, language, token_count) VALUES ('c', 'doc', 1, 0, '/', 'bẫy', 'vi', 1)",
                            "INSERT INTO releases(release_id, search_config, manifest, published_at, active) "
                            "VALUES ('fixture-r1', '{}', '{}', now(), true)",
                            "INSERT INTO release_members VALUES ('fixture-r1', 'doc', 1)",
                        ):
                            conn.execute(text(statement))
                    assert client.get("/health/ready").status_code == 200
                    response = client.post("/v1/retrieve", json=fixture("request"),
                                           headers={"Authorization": "Bearer " + os.environ["SK_READ_TOKEN"]})
                    assert response.status_code == 200 and response.json() == fixture("no_match")
                command.downgrade(config, "base")
                assert inspect(db).get_table_names() == ["alembic_version"]
            finally:
                db.dispose()
        finally:
            connection.execute(text(f"DROP DATABASE {name}"))
