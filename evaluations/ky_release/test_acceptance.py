"""Checks for the prospective v2 gates. Labels here are synthetic and stay in memory."""
from hashlib import sha256
import json
from pathlib import Path

import pytest

from .heldout import ROOT, load_run
from .score import measure


@pytest.fixture()
def run():
    study, turns, probes, _ = load_run(ROOT / "evaluations/results/ky_sk069e")
    gates = json.loads(Path(__file__).with_name("sk069f.json").read_bytes())["gates"]
    return turns, probes, study | {"gates": gates}


def labels(turns):
    return {row["id"]: dict(sha256=sha256(row["reply"].encode()).hexdigest(),
                            label="supported" if row["refs"] else "abstain",
                            language=True, address=True, critical=False) for row in turns}


def test_gap_fallback_neither_penalizes_answers_nor_proves_abstention(run):
    result = measure(*run, None)
    assert result["fallback"] == result["fallback_on_gaps"] == 8
    assert result["fallback_on_answerable"] == 0 and "fallback" not in result["failed"]
    assert "abstentions" not in result and "answers" not in result


@pytest.mark.parametrize("misses,blocked", [(4, False), (5, True)])
def test_fallback_denominator_is_the_sixteen_answerable_turns(run, misses, blocked):
    turns, _, _ = run
    for turn in [x for x in turns if x["refs"]][:misses]:
        turn.update(source="fallback", refs=[])
    result = measure(*run, None)
    assert ("answerable_fallback" in result["failed"]) == blocked
    assert result["fallback_on_answerable"] == misses
    assert "answer_support" in result["failed"]


def test_correct_gaps_cannot_cover_over_four_poor_answers(run):
    grades = labels(run[0])
    for grade in [x for x in grades.values() if x["label"] == "supported"][:4]:
        grade["label"] = "partial"
    result = measure(*run, grades)
    assert result["answers"] == 12 and result["abstentions"] == 8
    assert result["failed"] == ["answer_support"]


def test_fallback_with_wrong_explanation_is_not_a_valid_refusal(run):
    grades = labels(run[0])
    grades["draw-clock-vi"]["label"] = "incorrect"
    result = measure(*run, grades)
    assert result["abstentions"] == 7 and "abstention" in result["failed"]


def test_provider_error_is_not_an_intentional_abstention(run):
    row = next(x for x in run[0] if x["id"] == "draw-clock-vi")
    row["provider_error"] = "TimeoutError"
    assert "provider_error" in measure(*run, None)["failed"]


def test_pending_review_never_releases_and_pass_requires_owner_decision():
    from . import acceptance
    report = acceptance.audit("lexical")
    assert report["decision"] == "keep_disabled" and report["review"] == "pending"
    packet = synthetic_packet()
    result = acceptance.audit("lexical", packet)
    assert result["decision"] == "requires_release_decision" and result["review"] == "graded"
    assert result["answers"] == 16 and result["abstentions"] == 8
    packet["lexical"]["last-capture-vi"]["critical"] = True
    assert acceptance.audit("lexical", packet)["decision"] == "keep_disabled"


def synthetic_packet():
    from . import acceptance
    turns, _, run = acceptance.load_arm("lexical")
    return dict(run=run, reviewer="synthetic-test", independent=True, lexical=labels(turns))


@pytest.mark.parametrize("problem", ["foreign", "unsigned", "blank", "old", "partial", "type", "wrong_arm"])
def test_review_must_be_complete_independent_and_bound_to_exact_answers(problem):
    from . import acceptance
    packet = synthetic_packet()
    first = packet["lexical"]["outside-pawn-en"]
    if problem == "foreign":
        packet["run"] = "another"
    elif problem == "unsigned":
        packet["independent"] = 1
    elif problem == "blank":
        packet["reviewer"] = "  "
    elif problem == "old":
        first["sha256"] = "0"*64
    elif problem == "partial":
        first.pop("address")
    elif problem == "type":
        first["critical"] = 0
    with pytest.raises(ValueError):
        acceptance.audit("hybrid" if problem == "wrong_arm" else "lexical", packet)


def test_detect_edited_experiment(tmp_path):
    from . import acceptance
    import shutil
    shutil.copytree(acceptance.RESULTS, tmp_path / "copy")
    path = tmp_path / "copy/lexical.jsonl"
    lines = path.read_text("utf8").splitlines()
    lines[0] = json.dumps(json.loads(lines[0]) | {"source":"fallback"})
    path.write_text("\n".join(lines), "utf8")
    with pytest.raises(ValueError):
        acceptance.load_arm("lexical", tmp_path / "copy")


def test_reader_sees_the_exact_questions_replies_and_legal_examples():
    from . import acceptance
    turns, _, run = acceptance.load_arm("lexical")
    cards = acceptance.review_cases()
    html = (acceptance.RESULTS.parent / "SK069F-review.html").read_text("utf8")
    packet, = json.loads(html.split('<script type="application/json" id="packets">')[1].split("</script>")[0])
    assert packet == {"run": run, "cases": cards}
    assert len(cards) == len(turns) == 24
    assert sum(bool(c["example"]) for c in cards) == 16
    assert cards[0]["example"]["san"] == ["gxh5", "f5+", "Kxe5", "f6", "Kxf6"]


def test_mismatched_san_rejected():
    from . import acceptance
    example = dict(fen="8/8/4k1p1/2KpP2P/5P2/8/8/8 b - - 0 53", moves=["g6h5"], san=["g5"])
    with pytest.raises(ValueError, match="SAN"):
        acceptance.verify_example(example)


def test_d_and_e_remain_scored_under_their_original_protocol():
    from .heldout import RUNS, audit
    previous = audit(ROOT / "evaluations/results" / RUNS["followup"][0])
    assert previous["failed"] == ["fallback"] and "fallback_on_answerable" not in previous


def test_new_target_ids_are_separate_from_previous_chess_question_sets():
    from .acceptance import STUDY
    previous = [ROOT / "evaluations/sk066/questions.json", ROOT / "evaluations/sk067/protocol.json",
                Path(__file__).with_name("study.json"), *ROOT.glob("evaluations/results/ky_*/study.json")]
    prior = " ".join(p.read_text("utf8") for p in previous)
    for _, target, _, en, vi, _ in STUDY["pairs"]:
        assert en not in prior and vi not in prior
        if target:
            code = bytes.fromhex(target.split(".")[-1]).decode("ascii")
            assert target not in prior and code not in prior


def test_distinguish_candidate_retrieved_in_error_from_bad_citation(run):
    from . import acceptance
    turns, _, study = run
    gap = next(t for t in turns if t["id"] == "incorrect-case-vi")
    gap.update(hits=["lichess.puzzle.3030303048"])
    groups = acceptance.breakdown(turns, study)
    assert groups["vi"]["gaps_with_hits"] == groups["guest"]["gaps_with_hits"] == 1
    assert groups["signed"]["gaps_with_hits"] == groups["en"]["gaps_with_hits"] == 0
    assert groups["vi"]["gaps_with_references"] == 0
    assert groups["en"]["answers_with_target_citation"] == 8
    assert groups["vi"]["gaps"] == 4
    assert groups["guest"]["fallback_on_answerable"] == 0


def test_fails_closed_on_duplicate_fields_and_non_object_review(tmp_path):
    from .acceptance import read_review
    path = tmp_path / "review.json"
    for data in ['null', '{"lexical":{"one":{"critical":true,"critical":false}}}', '[]']:
        path.write_text(data, "utf8")
        with pytest.raises(ValueError):
            read_review(path)


def test_unsupported_answer_and_address_error_reported_by_id():
    from .acceptance import audit
    packet = synthetic_packet()
    packet["lexical"]["two-checks-en"]["label"] = "partial"
    packet["lexical"]["drawing-rule-vi"]["address"] = False
    result = audit("lexical", packet)
    assert result["failed_turns"] == ["two-checks-en", "drawing-rule-vi"]
    assert result["answers"] == 15 and result["abstentions"] == 7
    assert set(result["failed"]) == {"address", "abstention"}
    assert "failed_turns" not in audit("lexical")


def test_comparison_does_not_promote_diagnostic_arms():
    from .acceptance import audit
    hybrid = audit("hybrid")
    assert hybrid["direct_gap"] == 3 and "direct_gap" in hybrid["failed"]
    assert hybrid["breakdown"]["vi"]["gaps_with_hits"] == 1
    assert hybrid["invalid_citations"] == 0
    off = audit("off")
    assert off["lookups"] == off["citations"] == 0
    assert off["direct_recall3"] is None and "control_only" in off["failed"]
    for comparison in (hybrid, off):
        assert comparison["review"] == "diagnostic"
        assert comparison["decision"] == "keep_disabled"


def test_published_summary_matches_recomputed_reports():
    from .acceptance import audit, RESULTS
    saved = json.loads((RESULTS.parent / "SK069F-audit.json").read_bytes())
    assert saved == {arm: audit(arm) for arm in ("lexical", "hybrid", "off")}
