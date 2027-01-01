import pytest

from .rehearsal import stage_candidate, validate


def plan():
    return {
        "networks": {n: {"internal": True} for n in ("retrieval", "app", "ky", "storage")},
        "services": {
            "db": {"networks": ["app"]}, "frontend": {"networks": ["app"]},
            "ollama": {"networks": ["ky"]}, "knowledge-db": {"networks": ["storage"]},
            "knowledge-api": {"networks": ["storage", "retrieval"],
                              "environment": {"SK_READ_TOKEN": "sample"}},
            "backend": {"networks": ["app", "ky", "retrieval"], "environment": {
                "SENSEI_KNOWLEDGE_TOKEN": "sample", "SENSEI_KNOWLEDGE_ENABLED": "1",
                "SENSEI_KNOWLEDGE_BASE_URL": "http://senseiknowledge-api:8091",
                "SENSEI_KNOWLEDGE_TIMEOUT_MS": "1200"}},
        },
    }


def test_isolated_plan_and_rollback():
    config = plan()
    validate(config, True)
    with pytest.raises(ValueError):
        validate(config, False)
    backend = config["services"]["backend"]
    backend["environment"] = {}
    backend["networks"].remove("retrieval")
    validate(config, False)


@pytest.mark.parametrize("change", [
    {"ports": ["8080:80"]}, {"networks": ["app", "retrieval"]},
    {"environment": {"SENSEI_KNOWLEDGE_TOKEN": "sample"}},
    {"volumes": [{"type": "bind", "source": "/"}]},
])
def test_reject_exposure(change):
    config = plan()
    config["services"]["frontend"].update(change)
    with pytest.raises(ValueError):
        validate(config, True)


def test_staging_never_writes_to_an_existing_checkout(tmp_path):
    source = tmp_path / "chess"
    source.mkdir()
    with pytest.raises(FileExistsError):
        stage_candidate(source, source)
    with pytest.raises(ValueError, match="outside ChessSensei"):
        stage_candidate(source, source / "nested")
    assert not list(source.iterdir())


def test_final_candidate_only_keeps_model_resident_when_enabled():
    from .rehearsal import configure_final
    config = plan()
    configure_final(config, True)
    app = config["services"]["backend"]
    assert app["image"] == "sk069l-ready:candidate"
    assert app["environment"]["SENSEI_KY_KEEP_WARM"] == "1"
    validate(config, True)
    off = plan()
    backend = off["services"]["backend"]
    backend["networks"].remove("retrieval")
    backend["environment"] = {}
    configure_final(off, False)
    validate(off, False)
    assert "SENSEI_KY_KEEP_WARM" not in backend["environment"]
