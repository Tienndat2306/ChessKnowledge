"""Exercise the SK-06.9D grader without a provider or a live database."""
from hashlib import sha256
import json
from pathlib import Path
import shutil

import pytest

from . import score

FIRST = Path(__file__).parents[1] / "results/ky_heldout"


def test_followup_uses_its_own_release_and_review_packet():
    from .heldout import audit
    folder = FIRST.parent / "ky_sk069e"
    report = audit(folder)
    assert report["review"] == "pending" and report["decision"] == "keep_disabled"
    assert report["citations"] == 16 and report["direct_gap"] == 8
    assert report["invalid_citations"] == 0 and report["failed"] == ["fallback"]
    with pytest.raises(ValueError):
        audit(folder, grades())
    html = (FIRST.parent / "SK069E-review.html").read_text(encoding="utf8")
    packet, = json.loads(html.split('<script type="application/json" id="packets">')[1].split('</script>')[0])
    assert packet["run"] == report["run"]
    turns = [json.loads(row) for row in (folder / "lexical.jsonl").read_bytes().splitlines()]
    for case, turn in zip(packet["cases"], turns, strict=True):
        assert case["id"] == turn["id"] and case["refs"] == turn["refs"]
        assert case["reply"] == turn["reply"]
        assert case["sha256"] == sha256(turn["reply"].encode()).hexdigest()


@pytest.mark.parametrize("previous,replay", [("first","replay1"), ("second","replay2")])
def test_replay_preserves_questions_and_gates(previous, replay):
    from .heldout import RUNS, audit, load_run
    source = FIRST.parent / RUNS[previous][0]
    folder = FIRST.parent / RUNS[replay][0]
    before = load_run(source)[0]
    after = load_run(folder)[0]
    assert before["pairs"] == after["pairs"] and before["gates"] == after["gates"]
    assert before["release"] != after["release"]
    report = audit(folder)
    assert report["review"] == "pending" and report["run"] == RUNS[replay][1]
    assert report["citations"] == 16 and report["invalid_citations"] == 0
    assert report["failed"] == ["fallback"]


def test_heldout_protocol_and_pending_gates():
    from .heldout import audit
    report = audit(FIRST)
    assert report["review"] == "pending"
    assert report["ky_recall2"] == report["direct_recall3"] == 12
    assert report["direct_gap"] == 7
    assert report["citations"] == 10 and report["invalid_citations"] == 0
    assert report["max_supported_turns"] == 18
    assert report["fallback"] == 11
    assert "support" in report["failed"]
    assert "answers" not in report


def test_supplementary_run_and_independent_review_form():
    from .heldout import audit
    html = (FIRST.parent / "SK069D-review.html").read_text(encoding="utf8")
    packets = json.loads(html.split('<script type="application/json" id="packets">')[1].split('</script>')[0])
    assert len(packets) == 2
    for packet, folder in zip(packets, [FIRST, FIRST.parent / "ky_heldout_2"], strict=True):
        report = audit(folder)
        assert packet["run"] == report["run"]
        rows = [json.loads(line) for line in (folder / "lexical.jsonl").read_bytes().splitlines()]
        for case, row in zip(packet["cases"], rows, strict=True):
            assert case["id"] == row["id"] and case["reply"] == row["reply"]
            assert case["sha256"] == sha256(row["reply"].encode()).hexdigest()
            assert "label" not in case
    assert report["ky_recall2"] == 16 and report["citations"] == 12
    assert report["failed"] == ["fallback"]


def test_legacy_form_rejects_changed_response_context(tmp_path):
    from .heldout import audit
    for file in ("study.json", "lexical.jsonl", "lexical-direct.jsonl"):
        shutil.copyfile(FIRST / file, tmp_path / file)
    path = tmp_path / "lexical.jsonl"
    path.write_bytes(path.read_bytes().replace(b"pin explanation", b"other explanation"))
    with pytest.raises(ValueError):
        audit(tmp_path, grades())


def grades():
    # Synthetic labels exercise the import only. Never write into the study.
    rows = (json.loads(line) for line in (FIRST / "lexical.jsonl").read_bytes().splitlines())
    return {"lexical": {r["id"]: dict(sha256=sha256(r["reply"].encode()).hexdigest(),
            label="partial", critical=False, language=True, address=True) for r in rows}}


def test_first_form_can_be_scored_without_mutating_the_historical_protocol():
    from .heldout import audit
    result = audit(FIRST, grades())
    assert result["review"] == "graded" and result["answers"] == 0
    assert "support" in result["failed"] and result["decision"] == "keep_disabled"
    assert "scholar-en" in score.CASES and "pin-contrast-en" not in score.CASES


@pytest.mark.parametrize("change", ["missing", "stale", "unchecked", "empty", "foreign"])
def test_refuse_incomplete_or_mismatched_review(change):
    from .heldout import audit
    packet = grades()
    key = "pin-contrast-en"
    if change == "missing":
        del packet["lexical"][key]
    elif change == "foreign":
        packet["run"] = "wrong run"
    else:
        packet["lexical"][key].update({"stale": {"sha256":"0"*64}, "unchecked": {"language":1},
                                      "empty": {"label":""}}[change])
    with pytest.raises(ValueError):
        audit(FIRST, packet)


@pytest.mark.parametrize("field,value", [
    ("path","signed"), ("release","other"), ("study","another"),
    ("refs",["chess.wiki.pin.en.r99.c01"]), ("ms",float("nan")),
])
def test_wrong_path_release_study_revision_or_time_is_rejected(tmp_path, field, value):
    from .heldout import audit
    for file in ("study.json", "lexical.jsonl", "lexical-direct.jsonl"):
        shutil.copyfile(FIRST / file, tmp_path / file)
    path = tmp_path / "lexical.jsonl"
    rows = path.read_text(encoding="utf8").splitlines()
    rows[0] = json.dumps(json.loads(rows[0]) | {field: value})
    path.write_text("\n".join(rows), encoding="utf8")
    with pytest.raises(ValueError):
        audit(tmp_path)
