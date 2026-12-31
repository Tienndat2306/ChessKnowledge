"""Tests for error accounting, independent of Docker and the model."""
from hashlib import sha256

import pytest

from .score import CASES, STUDY, mark, timings, summarize


def fixture(case="scholar-en"):
    concept, language, _ = CASES[case]
    item = dict(id=case, arm="lexical", language=language, reply="Review fixture",
                refs=[f"{concept}.{language}.r1.c01"], hits=[concept])
    grade = dict(label="supported", sha256=sha256(item["reply"].encode()).hexdigest(),
                 language=True, address=True, critical=False)
    return item, grade


def test_scope_and_thresholds():
    assert len(CASES) == 24
    assert sum(bool(q[0]) for q in CASES.values()) == 16
    assert all(q[2] in ("con", "em") if q[1] == "vi" else q[2] == "you" for q in CASES.values())
    assert STUDY["gates"]["max_turn_ms"] == 38000


def test_wrong_lesson_with_valid_chunk():
    item, grade = fixture("smother-vi")
    assert mark(item, grade)["pass_turn"]
    wrong = "lichess.puzzle.3030314b52"
    result = mark(item | dict(refs=[wrong + ".vi.r3.c01"], hits=[wrong]), grade)
    assert result["invalid_reference"] and not result["pass_turn"] and not result["recall"]


def test_recall_is_distinct_from_helpfulness():
    item, grade = fixture()
    result = mark(item, grade | dict(label="partial"))
    assert result["recall"] and result["cited"] and not result["pass_turn"]
    no_lookup = mark(item | dict(refs=[], hits=[]), grade)
    assert not no_lookup["pass_turn"] and not no_lookup["recall"]
    for change in (dict(address=False), dict(language=False), dict(critical=True)):
        assert not mark(item, grade | change)["pass_turn"]


def test_unanswered_is_not_an_abstention():
    item, grade = fixture("stats-vi")
    item.update(refs=[], hits=[])
    assert not mark(item, grade | dict(label="unrelated"))["pass_turn"]
    assert mark(item, grade | dict(label="abstain"))["pass_turn"]


def test_changed_answer_needs_new_grade():
    item, grade = fixture()
    with pytest.raises(ValueError, match="Unreviewed"):
        mark(item | dict(reply="different"), grade)


def test_nearest_rank():
    assert timings([]) is None
    assert timings(list(range(1, 25))) == dict(median=12.5, p95=23, max=24)



def test_frozen_scores_and_report():
    import json
    from .report import ROOT, render

    results = summarize(ROOT)
    assert results == json.loads((ROOT / "summary.json").read_bytes())
    assert all(row["failed"] for row in results.values())
    assert (ROOT / "index.html").read_text("utf8") == render()
    topics = [json.loads(line) for line in (ROOT / "topics.jsonl").read_text("utf8").splitlines()]
    assert len({(row["concept"], row["language"]) for row in topics}) == STUDY["editions"]
    assert sum(bool(row["lookup"]) for row in topics) == 3
