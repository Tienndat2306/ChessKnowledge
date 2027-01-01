import csv
import json

import pytest

from . import score, sk069i, sk069l, sk069m
from .heldout import ROOT


def test_ai_diagnostic_is_reproducible_and_never_accepted_as_independent():
    data = sk069l.load()
    study, turns, probes, _, run = data
    packet = json.loads((sk069l.RESULTS.parent / "SK069L-ready-AI-review.json").read_bytes())
    assert packet["independent"] is False and packet["run"] == run
    grades = packet["assessments"]
    assert set(grades) == set(sk069i.cases_for(study))
    assert score.measure(turns, probes, study, grades) == packet["metrics"]
    assert packet["metrics"]["failed"] == ["abstention"]
    with pytest.raises(ValueError):
        sk069l.audit(data, packet)


def test_scope_matches_both_editions_of_local_pairs():
    data = sk069l.inventory()
    report = json.loads(sk069l.INVENTORY.read_bytes())
    with (ROOT / "docs/SK069M-scope.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 106
    assert {r["concept"] for r in rows} == {k for k,v in data.items() if v["scope"] == "local"}
    for row in rows:
        entry = data[row["concept"]]
        for field in ("source", "scope", "en_digest", "vi_digest", "en_revision", "vi_revision"):
            assert row[field] == entry[field]
        src = report["sources"][row["source"]]
        assert row["official_use"] == str(report["official_use"]) == "False"
        assert row["credit"] == src["credit"] and row["source_url"] == src["source_url"]
        assert row["license"] in src["evidence"]
        assert all(row[k] == str(v) for k,v in src["uses"].items())


def test_recorded_regression_covers_both_distinct_ids_and_the_countercheck():
    study = sk069l.protocol("ready")
    report = json.loads((sk069l.RESULTS.parent / "SK069M-regression.json").read_bytes())
    assert report["regression_only"] is True and report["backend"] != study["backend"]
    assert report["release"] == study["release"] and report["model"] == study["digest"]
    checks = list(sk069m.cases(study))
    assert len(report["turns"]) == len(checks) == 10
    for case, row in zip(checks, report["turns"]):
        assert row["id"] == case["id"]
        assert all(term in row["reply"] for term in case["required"])
        if case["chunk"]:
            assert row["source"] == "ollama" and row["refs"] == [case["chunk"]]
        else:
            assert row["source"] == "fallback" and not row["refs"] and "003eP" not in row["reply"]
