import json

import pytest

from ..sk066.score import read
from ..sk066.study import POLICY, digest
from .run import ROOT, cases, summarize


def recorded():
    return json.loads((ROOT.parent / "results/sk067/report.json").read_text("utf8"))


def test_regression_comparison():
    data = recorded()
    assert data["snapshot"] == POLICY["snapshot"]
    assert data["protocol_digest"] == digest((ROOT / "protocol.json").read_text("utf8").encode())
    assert data["protocol_digest"] == "73d8fe2af8d4b9c6b70bb87501ec72879fd9ebb67423a477f4717586f602f938"
    all_cases = list(cases())
    assert len(set(q["query"] for q in all_cases)) == len(all_cases) == 70
    control, _ = read()
    test = [q for q in all_cases if q["split"] == "test"]
    assert data["baseline"] == {q["id"]: control["rows"][q["id"]]["lexical"]["ids"] for q in test}
    expected = {q["id"] for q in all_cases}
    for scope in ("active", "trial"):
        summary = data[scope]["summary"]
        rows = data[scope]["rows"]
        assert set(rows) == expected
        for split in ("test", "lookup", "extra"):
            group = [q for q in all_cases if q["split"] == split]
            assert summary[split] == summarize(rows, group)
        for lang in ("en", "vi"):
            assert summary[lang] == summarize(rows, [q for q in test if q["lang"] == lang])
        assert summary["answers"] == summarize(rows, [q for q in test if q["answer"]])
    assert data["active"]["summary"]["test"]["failed"] == ["top1", "recall3"]
    for name, positive, gaps, excerpts in [
        ("test", 36, 12, 32), ("lookup", 6, 0, 6), ("extra", 8, 8, 6), ("answers", 12, 4, 10)
    ]:
        s = data["trial"]["summary"][name]
        assert not s["failed"]
        assert s["positives"] == s["top1"] == positive
        assert s["gaps"] == s["refused"] == gaps
        assert s["excerpts"] == excerpts and s["wrong_citation"] == 0


def test_bad_scope_and_missing_latency_are_rejected():
    rows = recorded()["trial"]["rows"]
    group = [q for q in cases() if q["split"] == "test"]
    rows["scholar-en"]["citation"] = rows["scholar-vi"]["citation"]
    with pytest.raises(ValueError, match="citation scope"):
        summarize(rows, group)
    rows = recorded()["trial"]["rows"]
    rows["scholar-en"]["ms"].pop()
    with pytest.raises(ValueError, match="repeat"):
        summarize(rows, group)


def test_unrelated_passage_cannot_pass_by_citing_itself():
    rows = recorded()["trial"]["rows"]
    group = [q for q in cases() if q["split"] == "test"]
    rows["scholar-en"] = rows["passed-en"]
    result = summarize(rows, group)
    assert result["wrong_citation"] == 1 and "wrong_citation" in result["failed"]
