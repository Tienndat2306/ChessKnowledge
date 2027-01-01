from copy import deepcopy

import pytest

from . import personal


def config():
    services = {k: dict(networks={"default": {}}) for k in
                ("frontend", "backend", "db", "ollama", "knowledge-db", "senseiknowledge-api")}
    for key, port in (("frontend","8080"),("db","5432")):
        services[key]["ports"] = [{"host_ip":"127.0.0.1","published":port}]
    for key in ("backend","frontend","senseiknowledge-api"):
        services[key]["image"] = personal.TAGS["knowledge" if key == "senseiknowledge-api" else key]
    services["backend"]["networks"]["retrieval"] = {}
    services["backend"]["environment"] = dict(SENSEI_KNOWLEDGE_ENABLED="1",
        SENSEI_KY_BASE_URL="http://ollama:11434", SENSEI_KNOWLEDGE_TOKEN="sample",
        SENSEI_KNOWLEDGE_BASE_URL="http://senseiknowledge-api:8091")
    services["knowledge-db"]["networks"] = {"corpus": {}}
    services["senseiknowledge-api"].update(networks={"corpus": {}, "retrieval": {}},
                                            environment={"SK_READ_TOKEN":"sample"})
    return dict(services=services, networks={k: {"internal":True} for k in ("retrieval","corpus")})


def test_local_only(monkeypatch):
    monkeypatch.setattr(personal, "info", lambda name: {"Config":{"Env":["SENSEI_KY_BASE_URL=http://ollama:11434"]}})
    plan = config()
    personal.check_config(plan)
    for service, change in [
        ("frontend", {"ports":[{"host_ip":"0.0.0.0","published":"8080"}]}),
        ("frontend", {"ports":[{"host_ip":"127.0.0.1","published":"8081"}]}),
        ("knowledge-db", {"ports":[{"published":"5433"}]}),
        ("ollama", {"networks":{"retrieval":{}}}),
        ("backend", {"image":"other"}),
    ]:
        bad = deepcopy(plan)
        bad["services"][service].update(change)
        with pytest.raises(ValueError):
            personal.check_config(bad)


def test_rollback_preserves_other_settings_and_line_endings(tmp_path, monkeypatch):
    monkeypatch.setattr(personal, "GAME", tmp_path)
    monkeypatch.setattr(personal, "PRIVATE", tmp_path)
    original = b"FIRST=1\r\n" + personal.BASE + b"\r\nOTHER=2"
    env = tmp_path / ".env"
    env.write_bytes(original)
    personal.set_overlay(True)
    assert env.read_bytes() == original.replace(personal.BASE, personal.ACTIVE)
    personal.set_overlay(False)
    assert env.read_bytes() == original
    with pytest.raises(ValueError):
        personal.set_overlay(False)

