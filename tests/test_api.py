from copy import deepcopy

import pytest
from pydantic import ValidationError

from senseiknowledge import api
from senseiknowledge.contracts import Lookup, Result
from senseiknowledge.settings import database_url
from conftest import fixture

URL = "/v1/retrieve"


def check(response, status, name):
    assert response.status_code == status
    assert response.json() == fixture(name)
    assert response.headers["cache-control"] == "no-store"


def test_empty(client):
    assert client.get("/health/live").json() == {"status": "live"}
    check(client.get("/health/ready"), 503, "not_ready")
    check(client.post(URL, json=fixture("request")), 503, "not_ready")


def test_auth_before_parsing(client):
    del client.headers["Authorization"]
    check(client.post(URL, content=b"bad"), 401, "unauthorized")
    check(client.post(URL, headers={"Authorization": "Bearer wrong"}), 401, "unauthorized")


@pytest.mark.parametrize("patch", [
    {"request_id": "short"}, {"request_id": "A" * 37}, {"query": " "},
    {"language": "auto"}, {"domain": "go"}, {"query": "ế" * 601},
    {"top_k": 0}, {"top_k": 6}, {"top_k": True}, {"top_k": "3"},
    {"user_id": "secret"}, {"fen": "secret"}, {"messages": []},
    {"url": "secret"}, {"sql": "secret"}, {"model": "secret"},
])
def test_invalid(client, patch):
    check(client.post(URL, json=fixture("request") | patch), 422, "invalid_request")


def test_limits(client):
    check(client.post(URL, json=fixture("request"), headers={"Cookie": "x=y"}), 422, "invalid_request")
    for data in [b"{" + b" " * 9000 + b"}", b"{", b"\xff"]:
        check(client.post(URL, content=data, headers={"Content-Type": "application/json"}),
              422, "invalid_request")


def test_rate_limit(client, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(api, "time", SimpleNamespace(monotonic=lambda: 123))
    for _ in range(60):
        assert client.post(URL, json=fixture("request")).status_code == 503
    check(client.post(URL, json=fixture("request")), 429, "rate_limited")


def test_contract(client, monkeypatch):
    assert client.app.openapi() == fixture("openapi")
    lookup = Lookup.model_validate(fixture("request"))
    Result.model_validate(fixture("ok")).check_request(lookup)
    monkeypatch.setattr(api, "active_release", lambda engine: "fixture-r1")
    monkeypatch.setattr(api, "search", lambda engine, req: Result.model_validate(fixture("no_match")))
    assert client.get("/health/ready").status_code == 200
    check(client.post(URL, json=lookup.model_dump()), 200, "no_match")
    for language in ("en", "vi"):
        for domain in ("chess", "xiangqi"):
            req = Lookup(request_id=lookup.request_id, language=language, domain=domain, query="  tốt  ")
            assert req.query == "tốt" and req.top_k == 3
            check(client.post(URL, json=req.model_dump()), 200, "no_match")


def test_reject_invalid_evidence():
    data = fixture("ok")
    for patch in [{"revision": 0}, {"text": "t" * 1201}, {"domain": "xiangqi"},
                  {"language": "en"}, {"example": data["hits"][0]["example"] | {"moves_uci": ["e2e4"] * 41}}]:
        changed = deepcopy(data)
        changed["hits"][0].update(patch)
        with pytest.raises(ValueError):
            Result.model_validate(changed).check_request(Lookup.model_validate(fixture("request")))
    with pytest.raises(ValidationError):
        Result.model_validate(data | {"hits": data["hits"] * 2})


def test_settings(client, monkeypatch):
    password = "a@:/%?#" * 6
    monkeypatch.setenv("SK_DB_PASSWORD", password)
    assert database_url().password == password
    for bad in ("", password, "<generate-a-separate-random-service-token>"):
        monkeypatch.setenv("SK_READ_TOKEN", bad)
        with pytest.raises(ValueError):
            api.create_app()
