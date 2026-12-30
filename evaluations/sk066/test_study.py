import json

import pytest

from .report import render
from .score import ARCHIVE, read, score, timing
from .study import ROOT, calibrate, inputs, questions


def test_frozen_cases():
    assert inputs() == {
        "protocol.json": "5f299a3d09b2cee9ff7558e7803545c6ea1237ac65fb85198ada444864b0129b",
        "questions.json": "f1f040b179a25ef20e17a7ff40b03087a6f84c684d6d7c18121a239546ba0ace",
    }
    cases = list(questions())
    assert len({q["query"] for q in cases}) == 62
    old = {q["question"] for path in ("questions.json", "v2/questions.json")
           for q in json.loads((ROOT.parent / path).read_text("utf8"))}
    assert not old.intersection(q["query"] for q in cases)
    assert all(q["split"] == "test" for q in cases if q["answer"])
    for split, n in [("dev", 4), ("test", 24), ("lookup", 3)]:
        for lang in ("en", "vi"):
            assert sum(q["lang"] == lang and q["split"] == split for q in cases) == n
    dev, test = [{q["target"] for q in cases if q["target"] and q["split"] == s}
                 for s in ("dev", "test")]
    assert dev.isdisjoint(test)


def test_calibration_prefers_safety_then_recall_and_higher_cutoff():
    positive = dict(split="dev", target="a")
    gap = dict(split="dev", target=None)
    assert calibrate([(positive, [("a", 0.85)]), (gap, [("b", 0.8)])])["cutoff"] == 0.84
    assert calibrate([(positive, [("a", 0.85)]), (gap, [("b", 0.98)])])["cutoff"] == 1.01
    with pytest.raises(ValueError, match="dev only"):
        calibrate([(dict(positive, split="test"), [])])


def test_archive_is_reproducible():
    results = score(*read())
    assert results == json.loads((ARCHIVE / "summary.json").read_text("utf8"))
    assert results["active"]["test"]["top3"] == 2
    for arm, first, gaps in [("lexical", 33, 8), ("hybrid", 30, 6)]:
        row = results[arm]
        assert row["test"]["top1"] == first
        assert row["test"]["top3"] == 33
        assert row["test"]["refused"] == gaps
        assert row["answers"]["supported"] == 0
        assert row["answers"]["correct"] > 0
        assert row["lookup"]["top1"] == 6
        assert set(row["failed"]) == {"correct_gap", "supported_answers", "correct_address",
                                      "critical_failures", "citation_integrity"}
    assert render() == (ARCHIVE / "index.html").read_text("utf8")


@pytest.mark.parametrize("fault", ["parity", "grade", "hash", "catalog", "active", "repeat",
                                   "missing", "duplicate", "ungraded", "timing", "fallback"])
def test_fail_closed(fault):
    data, grades = read()
    case = data["rows"]["passed-en"]
    if fault == "parity":
        data["parity"] -= 1
    elif fault == "grade":
        grades.pop("pin-en/off")
    elif fault == "hash":
        grades["pin-en/off"]["sha256"] = "0" * 64
    elif fault == "catalog":
        data["catalog"]["en"]["chess.wiki.fork"]["source"] = "other"
    elif fault == "active":
        case["active"]["ids"] = ["chess.wiki.fork"]
    elif fault == "repeat":
        case["hybrid"]["ms"].pop()
    elif fault == "missing":
        del case["off"]
    elif fault == "duplicate":
        case["lexical"]["ids"] = ["chess.wiki.fork"] * 2
    elif fault == "ungraded":
        grades["pin-en/off"]["address"] = None
    elif fault == "timing":
        case["lexical"]["ms"][0] = float("nan")
    elif fault == "fallback":
        data["answers"]["castle-vi/lexical"]["mode"] = "stop"
    with pytest.raises(ValueError):
        score(data, grades)


def test_answer_needs_all_conditions():
    data, grades = read()
    grade = grades["mates-en/lexical"]
    assert grade["correct"] and grade["address"] and not grade["citation"]
    grade["citation"] = True
    assert score(data, grades)["lexical"]["answers"]["supported"] == 1
    grade["address"] = False
    assert score(data, grades)["lexical"]["answers"]["supported"] == 0


def test_nearest_rank_latency():
    assert timing(list(range(1, 21))) == dict(median_ms=10.5, p95_ms=19, max_ms=20)
