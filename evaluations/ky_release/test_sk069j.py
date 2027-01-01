"""Replay checks on the SK-06.9I questions, including actual session continuity."""
from copy import deepcopy
import json

import pytest

from . import sk069i, sk069j


def test_regression_plan_does_not_change_prompts_or_gates():
    plan = sk069j.plan()
    original = sk069i.protocol()
    assert plan["backend"] != original["backend"]
    for key in original.keys() - {"id", "protocol", "backend"}:
        assert plan[key] == original[key]
    edited = deepcopy(plan)
    edited["pairs"][5][4] = "different"
    with pytest.raises(ValueError):
        sk069j.check_plan(edited)


def test_deleting_link_or_citing_another_lesson_is_detected():
    plan = sk069j.plan()
    cases = sk069i.cases_for(plan)
    parent = dict(id="thread-open-en", refs=["placeholder"], language="en",
                  hits=[cases["thread-open-en"][0]], previous=None, turn=1, ui="en")
    child = parent | dict(id="thread-next-en", previous=parent["id"], turn=2)
    sk069i.validate_threads(plan, [parent, child])
    with pytest.raises(ValueError):
        sk069i.validate_threads(plan, [parent, child | dict(previous=None)])
    assert not sk069i.mark(child, None, cases)["cited"]


def test_follow_ups_match_the_replayed_board():
    data = sk069j.load()
    report = sk069j.compare(data)
    assert report["regression_only"] and report["decision"] == "keep_disabled"
    assert report["baseline"]["citations"] == 45 and report["baseline"]["provider_errors"] == 4
    assert report["groups"]["implicit_follow_ups"]["cited"] == 6
    assert report["provider_errors"] == 0 and not report["lost_citations"]
    assert report["citations"] == 52 and not report["missing_lookup"]
    assert report["fallback_on_gaps"] == 8 and not report["gaps_with_references"]
    assert report == json.loads(sk069j.REPORT.read_bytes())
    turns = {r["id"]: r for r in data[1]}
    for lang in ("en", "vi"):
        for family in ("thread-next", "thread-end"):
            row = turns[family + "-" + lang]
            assert row["lookup"] == "Lichess 000rZ"
            assert row["refs"] == turns[row["previous"]]["refs"]
            assert all(square in row["reply"] for square in ("g4", "h2"))
            assert row["reply"] != turns[row["previous"]]["reply"]
        row = turns["second-next-" + lang]
        assert row["lookup"] == "Lichess 001h8"
        assert all(square in row["reply"] for square in ("c7", "g7", "h7"))
        assert ("queen" if lang == "en" else "hậu") in turns["discovery-role-" + lang]["reply"]
        assert "Kxf2" in turns["king-recapture-" + lang]["reply"]
