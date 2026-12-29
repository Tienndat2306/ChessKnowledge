from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from conftest import fixture
from senseiknowledge import api
from senseiknowledge.retrieval import active_release


def test_release_requires_published_member_and_readable_chunk():
    db = create_engine("sqlite://")
    assert active_release(db) is None
    with db.begin() as conn:
        conn.execute(text("CREATE TABLE releases(release_id, active, strategy, published_at)"))
        conn.execute(text("CREATE TABLE release_members(release_id, document_id, revision)"))
        conn.execute(text("CREATE TABLE chunks(document_id, revision, search_vector)"))
        conn.execute(text("INSERT INTO releases VALUES ('r1', true, 'lexical', '2026-12-29')"))
        conn.execute(text("INSERT INTO release_members VALUES ('r1', 'vi', 2)"))
        conn.execute(text("INSERT INTO chunks VALUES ('vi', 1, 'old')"))
    assert active_release(db) is None
    with db.begin() as conn:
        conn.execute(text("INSERT INTO chunks VALUES ('vi', 2, 'current')"))
    assert active_release(db) == "r1"
    with db.begin() as conn:
        conn.execute(text("UPDATE releases SET active = false"))
    assert active_release(db) is None
    db.dispose()


def test_missing_schema(monkeypatch):
    monkeypatch.setenv("SK_READ_TOKEN", "test-only-bearer-token-with-no-authority")
    monkeypatch.setenv("SK_DB_PASSWORD", "test-only-password-with-no-authority")
    monkeypatch.setattr(api, "create_engine", lambda *a, **kw: create_engine("sqlite://"))
    with TestClient(api.create_app()) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 503
        response = client.post("/v1/retrieve", json=fixture("request"),
                               headers={"Authorization": "Bearer test-only-bearer-token-with-no-authority"})
        assert response.status_code == 503
        assert response.json() == fixture("not_ready")
