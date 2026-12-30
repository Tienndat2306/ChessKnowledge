"""Offline SK-04.1F regression tests. No generation, network or active account."""
from collections import Counter
import hashlib

import pytest

from .followup import ROOT, STUDY, read
from .review_followup import references, unmask
from .score import retrieval
from .score_followup import score

ARCHIVE = STUDY.parent / "results/v2"


def test_separate_sets_and_frozen_inputs():
    cases = read(STUDY / "questions.json")
    assert len(cases) == len({c["id"] for c in cases}) == 46
    assert Counter(c["split"] for c in cases) == {"dev": 6, "test": 28, "regression": 12}
    assert Counter(c["split"] for c in cases if c["ky"]) == {"test": 16, "regression": 12}
    assert not {c["question"] for c in cases} & {c["question"] for c in read(STUDY.parent / "questions.json")}
    assert read(STUDY / "protocol.json")["gates"] == read(STUDY.parent / "protocol.json")["gates"]
    for family in {c["family"] for c in cases}:
        assert len({c["split"] for c in cases if c["family"] == family}) == 1
    for case in cases:
        pair, lang = case["id"].rsplit("-", 1)
        assert case["language"] == lang
        other = next(c for c in cases if c["id"] == pair + ("-en" if lang == "vi" else "-vi"))
        for key in ("family", "expected", "ky", "split", "domain", "rubric"):
            assert other[key] == case[key]


def test_materialized_study():
    pytest.importorskip("psutil", reason="The disposable study builder uses the benchmark environment")
    cases = read(STUDY / "questions.json")
    refs = references()
    assert len(refs) == read(STUDY / "protocol.json")["chunks"] == 34
    assert "Qh4#" in refs["chess.study.mate.en.r1.c01"]
    for case in cases:
        if case["expected"]:
            assert f"{case['expected']}.{case['language']}.r1.c01" in refs
        assert not any(case["question"] in text for text in refs.values())


def test_followup_archive():
    bundle = read(ARCHIVE / "measurements.json")
    grades = read(ARCHIVE / "grades.json")
    summary = score(bundle, grades)
    assert summary == read(ARCHIVE / "summary.json")
    assert not summary["release_authorized"]
    for name, digest in bundle["off"]["pins"].items():
        if name.startswith(("evaluations/", "fixtures/")):
            assert hashlib.sha256((ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == digest
    for arm, result in bundle.items():
        assert len(result["turns"]) == 28 and all("answer" not in r for r in result["turns"])
        assert summary[arm]["teacher"]["samples"] == 16
        coverage = summary[arm]["coverage"]
        assert coverage["positives"] == 12 and coverage["gaps"] == 4
        assert coverage["supported"] + coverage["correct_abstentions"] == summary[arm]["teacher"]["supported"]
        assert summary[arm]["regression"]["teacher"]["samples"] == 12
        if arm != "off":
            assert summary[arm]["retrieval"]["samples"] == 84
            assert summary[arm]["regression"]["retrieval"]["samples"] == 36


def test_masked_review_round_trip():
    bundle = read(ARCHIVE / "measurements.json")
    grades = read(ARCHIVE / "grades.json")
    keys, answers = {}, {}
    for arm, cases in grades.items():
        for case, grade in cases.items():
            ticket = str(len(keys))
            keys[ticket] = [arm, case, grade["hash"]]
            answers[ticket] = {k: v for k, v in grade.items() if k != "hash"}
    assert len(keys) == 84
    recovered, summary = unmask(bundle, keys, answers)
    assert recovered == grades and summary == read(ARCHIVE / "summary.json")
    answers["0"]["hash"] = "changed"
    with pytest.raises(ValueError):
        unmask(bundle, keys, answers)


@pytest.mark.parametrize("fault", ["missing", "hash", "pins", "image", "unstable", "citation",
                                   "ungraded", "unrelated", "contamination", "critical"])
def test_bad_followup(fault):
    bundle = read(ARCHIVE / "measurements.json")
    grades = read(ARCHIVE / "grades.json")
    item = bundle["lexical"]
    if fault == "missing":
        item["retrieval"].pop()
    if fault == "hash":
        item["turns"][0]["hash"] = "changed"
    if fault == "pins":
        item["pins"]["coach/ky_support.py"] = "changed"
    if fault == "image":
        item["ollama_image"] = "other"
    if fault == "unstable":
        item["retrieval"][-1]["hits"] = ["unobserved"]
    if fault == "citation":
        item["turns"][0]["citations"] = ["wrong.en.r1.c01"]
    if fault == "ungraded":
        grades["lexical"]["mate-en"]["supported"] = None
    if fault == "unrelated":
        with pytest.raises(ValueError):
            unmask(bundle, {"one": []}, {"two": {}})
        return
    if fault == "contamination":
        bundle["off"]["retrieval"] = item["retrieval"]
    if fault == "critical":
        grades["lexical"]["pawn-vi"]["critical"] = True
        assert "regression" in score(bundle, grades)["lexical"]["failed"]
        return
    with pytest.raises(ValueError):
        score(bundle, grades)


@pytest.mark.parametrize("name", ["e5", "bge"])
def test_diagnostic_is_separate(name):
    record = read(ARCHIVE / f"{name}-extra.json")
    assert record["protocol"] == read(STUDY / "protocol.json")["id"]
    cases = {c["id"]: c for c in read(STUDY / "questions.json")}
    assert record["repeats"] == 1
    assert record["summary"] == retrieval(record["retrieval"], cases, 1)
    assert record["summary"]["samples"] == 28
