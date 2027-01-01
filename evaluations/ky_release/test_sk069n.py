import json
from copy import deepcopy

import pytest

from . import sk069i, sk069l, sk069n, sk069n_backup
from .heldout import ROOT


def test_new_prompts_and_distinct_trial_release():
    bank = sk069n.protocol()
    old = sk069l.protocol("ready")
    assert bank["release"] != old["release"]
    assert bank["backend"] == json.loads((sk069n.RESULTS.parent / "SK069M-regression.json").read_bytes())["backend"]
    assert len({t for _, t, *_ in bank["pairs"] if t and t.startswith("lichess.")}) == 9
    assert len({q for r in bank["pairs"] for q in r[3:5]}) == 60
    assert bank["gates"] == old["gates"]
    with pytest.raises(ValueError, match="Previously tested puzzle"):
        sk069i.validate_protocol(bank, snapshot=sk069n.SNAPSHOT)
    changed = deepcopy(bank)
    changed["pairs"][0][3] = old["pairs"][0][3]
    with pytest.raises(ValueError, match="Repeated prompt"):
        sk069i.validate_protocol(changed, snapshot=sk069n.SNAPSHOT, reuse_retrieval_ids=True,
                                 additional=[sk069l.BUILDS["ready"][0]])


def test_trial_does_not_authorize_player_rollout():
    decision = json.loads((ROOT / "docs/SK069N-decision.json").read_bytes())
    assert decision["owner_confirmed_usage_pairs"] == 106
    assert decision["player_rollout_authorized"] is False
    assert decision["independent_human_review"] is False
    assert "personal_trial_8081" in decision["authorized"]
    compose = (ROOT / "compose.sk069n.yaml").read_text("utf8")
    assert compose.count("ports:") == 1 and "127.0.0.1:8081:80" in compose
    assert "8080" not in compose and "sk069g_chessdata" not in compose
    assert "SK_DB_USER: ky_reader" in compose and "OLLAMA_NO_CLOUD" in compose


def test_reject_backup_mismatch(monkeypatch, tmp_path):
    monkeypatch.setattr(sk069n_backup, "BACKUPS", tmp_path)
    (tmp_path / "checks.json").write_text('{"release":{"sha256":"wrong"}}')
    (tmp_path / "release.dump").write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="checksum"):
        sk069n_backup.verified_dump("release")


def test_restore_refuses_nonempty_database(monkeypatch):
    monkeypatch.setattr(sk069n_backup, "sql", lambda *args: "1")
    with pytest.raises(ValueError, match="empty database"):
        sk069n_backup.restore("dummy", b"test")


def test_frozen_trial_report_and_scope():
    data = sk069n.load()
    folder = sk069n.RESULTS.parent
    ai = json.loads((folder / "SK069N-AI-review.json").read_bytes())
    report = json.loads((folder / "SK069N-audit.json").read_bytes())
    assert sk069n.audit(data, ai) == report
    assert not report["failed"] and not report["ai_assessment"]["failed"]
    assert report["citations"] == 52 and report["ai_assessment"]["abstentions"] == 8
    assert report["player_rollout"] is False
    inventory = json.loads((ROOT / "docs/SK069N-inventory.json").read_bytes())
    assert inventory["release"] == report["release"]
    assert inventory["members"] == sk069l.members(sk069l.inventory())
    assert inventory["register_sha256"] == sk069n.digest(ROOT / "docs/SK069M-scope.csv")
    with pytest.raises(ValueError):
        sk069i.audit(data, ai)

