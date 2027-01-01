from copy import deepcopy
from pathlib import Path

import pytest

from . import public_release


def sample_config():
    return {
        "services": {
            "db": {"networks": {"default": {}}},
            "frontend": {
                "build": {"context": ".", "dockerfile": "frontend/Dockerfile"},
                "ports": [{"host_ip": "127.0.0.1", "published": "8080"}],
                "networks": {"default": {}},
            },
            "backend": {
                "build": {"context": ".", "dockerfile": "backend/Dockerfile"},
                "environment": {
                    "SENSEI_KY_KEEP_WARM": "1",
                    "SENSEI_KNOWLEDGE_ENABLED": "1",
                    "SENSEI_KNOWLEDGE_BASE_URL": "http://senseiknowledge-api:8091",
                    "SENSEI_KNOWLEDGE_TOKEN": "token-value",
                },
                "networks": {"default": {}, "ky": {}, "retrieval": {}},
            },
            "ollama": {
                "environment": {
                    "OLLAMA_NO_CLOUD": "1",
                    "OLLAMA_NUM_PARALLEL": "1",
                    "OLLAMA_MAX_LOADED_MODELS": "1",
                },
                "networks": {"ky": {}},
            },
            "knowledge-db": {"networks": {"corpus": {}}},
            "senseiknowledge-api": {
                "environment": {
                    "SK_DB_USER": "ky_reader",
                    "PGOPTIONS": "-c default_transaction_read_only=on",
                    "SK_READ_TOKEN": "token-value",
                    "SK_SEARCH_MODE": "lexical",
                },
                "networks": {"corpus": {}, "retrieval": {}},
            },
        },
        "networks": {
            "ky": {"internal": True},
            "corpus": {"internal": True},
            "retrieval": {"internal": True},
        },
    }


def test_public_decision_and_proxy_template():
    plan = public_release.check_public_decision()
    assert plan["pairs"] == 106 and plan["editions"] == 212
    assert plan["owner_confirmed_review"] is True
    assert plan["blind_third_party_human_review"] is False
    public_release.check_caddyfile()


def test_public_compose_hardening_guards():
    cfg = sample_config()
    public_release.check_public_config(cfg)
    for service, patch in [
        ("db", {"ports": [{"host_ip": "127.0.0.1", "published": "5432"}]}),
        ("frontend", {"ports": [{"host_ip": "0.0.0.0", "published": "8080"}]}),
        ("frontend", {"build": None}),
        ("knowledge-db", {"ports": [{"published": "5433"}]}),
        ("senseiknowledge-api", {"environment": {"SK_DB_USER": "postgres"}}),
        ("ollama", {"environment": {"OLLAMA_NO_CLOUD": "0"}}),
    ]:
        bad = deepcopy(cfg)
        bad["services"][service].update(patch)
        with pytest.raises(ValueError):
            public_release.check_public_config(bad)


def test_attribution_ui_if_chesssensei_present():
    if Path("D:/Game/ChessSensei").exists():
        public_release.check_attribution_ui(Path("D:/Game/ChessSensei"))
