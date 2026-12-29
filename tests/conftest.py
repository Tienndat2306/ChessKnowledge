import json
import secrets
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from senseiknowledge import api

ROOT = Path(__file__).resolve().parents[1]


def fixture(name):
    return json.loads((ROOT / "contracts/v1" / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("SK_DB_PASSWORD", secrets.token_hex(24))
    token = secrets.token_hex(24)
    monkeypatch.setenv("SK_READ_TOKEN", token)
    monkeypatch.setattr(api, "active_release", lambda engine: None)
    monkeypatch.setattr(api, "search", lambda engine, lookup: None)
    with TestClient(api.create_app(), headers={"Authorization": f"Bearer {token}"}) as c:
        yield c
