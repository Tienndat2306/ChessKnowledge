from copy import deepcopy
import json
import pytest

from . import sk069i, sk069k


def test_fresh_questions_and_frozen_pilot():
    study = sk069k.protocol()
    assert len(study["pairs"]) == 30
    puzzles = {p[1] for p in study["pairs"] if (p[1] or "").startswith("lichess.")}
    assert len(puzzles) == 16
    for idx in (1, 3):
        reused = deepcopy(study)
        reused["pairs"][6][idx] = sk069i.protocol()["pairs"][6][idx]
        with pytest.raises(ValueError):
            sk069k.validate_protocol(reused)
    study["backend"] = sk069i.protocol()["backend"]
    with pytest.raises(ValueError, match="Snapshot"):
        sk069k.validate_protocol(study)


def test_context_gates_are_stricter_than_overall_recall():
    groups = {"implicit_follow_ups": {"turns": 6, "cited": 6},
              "language_changes": {"turns": 2, "cited": 2}}
    assert sk069k.context_failures(groups) == []
    for key in groups:
        bad = deepcopy(groups)
        bad[key]["cited"] -= 1
        assert sk069k.context_failures(bad) == [key]


def test_even_perfect_grades_do_not_clear_demo_for_official_use():
    result = sk069k.release_check([], "graded")
    assert result["decision"] == "keep_disabled"
    assert result["scope_pairs"] == {"demo": 1, "local": 106}
    assert result["blockers"] == ["release_scope", "owner_decision"]
    pending = sk069k.release_check(["provider_error"], "pending")
    assert {"acceptance", "independent_review"} <= set(pending["blockers"])


def test_initial_run_and_replay_are_distinct():
    original = sk069k.load()
    current = sk069k.replay_protocol()
    assert current["backend"] != original[0]["backend"]
    for key in ("pairs", "continue_from", "gates", "release", "knowledge"):
        assert current[key] == original[0][key]
    result = sk069k.audit(original)
    assert result["failed"] == ["provider_error", "language_changes"]
    assert result["citations"] == 48 and result["groups"]["implicit_follow_ups"]["cited"] == 6
    assert result["review"] == "pending"
    assert result["decision"] == "keep_disabled"


def test_offline_form_matches_initial_answers_and_rejects_other_runs():
    data = sk069k.load()
    html = sk069k.render(data)
    assert "sk069k-initial-grades.json" in html and "SK-06.9I" not in html
    assert (sk069k.RESULTS.parent / "SK069K-review.html").read_text("utf8") == html
    assert json.loads((sk069k.RESULTS.parent / "SK069K-audit.json").read_bytes()) == sk069k.audit(data)
    with pytest.raises(ValueError, match="Wrong review packet"):
        sk069k.audit(data, dict(run=sk069i.RUN, independent=True, reviewer="test", lexical={}))


def test_regression_cannot_be_treated_as_unseen():
    data = sk069k.load_replay()
    result = sk069k.audit(data)
    assert result["regression_only"]
    assert "fresh_evaluation" in result["blockers"]
    assert result["decision"] == "keep_disabled"
    assert result["failed"] == [] and result["citations"] == result["positives"] == 52
    assert result["provider_errors"] == result["invalid_citations"] == 0
    assert result["lost_citations"] == [] and len(result["recovered_citations"]) == 4
    assert "answers" not in result and "abstentions" not in result
    for turn in data[1]:
        if turn["id"].startswith("guard-why-"):
            assert all(square in turn["reply"] for square in ("h2", "h5", "g3"))
    base = sk069k.REPLAY.parent
    assert json.loads((base / "SK069K-regression-audit.json").read_bytes()) == result
    assert (base / "SK069K-regression-review.html").read_text("utf8") == sk069k.render(data)
    with pytest.raises(ValueError, match="Wrong review packet"):
        sk069k.audit(data, dict(run=sk069k.RUN, independent=True, reviewer="test", lexical={}))
