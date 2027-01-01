"""SK-06.9I uses a fresh question bank and actual signed conversation paths."""
from copy import deepcopy
import json

import pytest

from . import sk069i as study


def test_question_bank():
    data = study.protocol()
    study.validate_protocol(data)
    assert len(data["pairs"]) == 30
    assert len(data["continue_from"]) == 8
    assert sum(key[-2:] != prev[-2:] for key, prev in data["continue_from"].items()) == 2
    assert sum(pair[1] is None for pair in data["pairs"]) == 4


@pytest.mark.parametrize("problem", ["repeat", "future", "orphan", "wrong_arm"])
def test_bad_bank(problem):
    data = deepcopy(study.protocol())
    if problem == "repeat":
        data["pairs"][1][3] = data["pairs"][0][3]
    if problem == "future":
        data["continue_from"]["thread-open-vi"] = "thread-end-vi"
    if problem == "orphan":
        data["continue_from"].pop(next(iter(data["continue_from"])))
    if problem == "wrong_arm":
        data["arms"] = ["off"]
    with pytest.raises(ValueError):
        study.validate_protocol(data)


def test_only_signed_prior_turns_are_linked():
    plan = study.protocol()
    turns = []
    for key, (_, lang, _) in study.cases_for(plan).items():
        parent = plan["continue_from"].get(key)
        step = 1 + next((row["turn"] for row in turns if row["id"] == parent), 0)
        turns.append(dict(id=key, previous=parent, ui=parent[-2:] if parent else lang, turn=step))
    study.validate_threads(plan, turns)
    turns[-1]["turn"] = 1
    with pytest.raises(ValueError, match="conversation"):
        study.validate_threads(plan, turns)


def test_grading_packet_rejects_reused_or_incomplete_grades():
    packet = dict(run="abc", independent=True, reviewer="reader",
                  lexical={"key": dict(label="supported", sha256="test",
                                       language=True, address=True, critical=False)})
    assert study.unpack(packet, "abc", {"key"}) == packet["lexical"]
    for change in (dict(independent=False), dict(reviewer=" "), dict(run="other"), dict(lexical={})):
        with pytest.raises(ValueError):
            study.unpack(packet | change, "abc", {"key"})


def test_switch_card_includes_only_its_actual_prior_turn():
    turns = [dict(id=key, reply="answer " + key, refs=[], previous=study.protocol()["continue_from"].get(key))
             for key in ("switch-start-en", "switch-start-vi", "switch-end-en", "switch-end-vi")]
    cards = study.cards(study.protocol(), turns, {})
    assert [c["id"] for c in cards[-1]["context"]] == ["switch-start-en"]
    assert cards[-2]["context"][0]["reply"] == "answer switch-start-vi"
    assert cards[-1]["who"] == "con" and cards[-2]["who"] == "you"


def test_only_exact_answers_can_receive_credit():
    study_data = study.protocol()
    cases = study.cases_for(study_data)
    row = dict(id="fork-safety-en", arm="lexical", reply="example", language="en", hits=["chess.wiki.fork"],
               refs=["chess.wiki.fork.en.r2.c01"])
    grade = dict(sha256=study.sha256(b"example").hexdigest(), label="supported",
                 language=True, address=True, critical=False)
    assert study.mark(row, grade, cases)["pass_turn"]
    assert not study.mark(row | dict(refs=[]), grade, cases)["pass_turn"]
    with pytest.raises(ValueError, match="Unreviewed"):
        study.mark(row | dict(reply="changed"), grade, cases)


def test_review_cannot_inject_markup_or_omit_previous_turns():
    plan = study.protocol()
    turns = [dict(id=key, reply="</script><b>unsafe</b>", refs=[], previous=plan["continue_from"].get(key))
             for key in study.cases_for(plan)]
    html = study.render((plan, turns, [], {}, "synthetic"))
    assert "</script><b>" not in html
    payload, = json.loads(html.split('<script type="application/json" id="packets">')[1].split("</script>")[0])
    assert len(payload["cases"]) == 60
    assert len(payload["cases"][50]["context"]) == 2
    assert payload["cases"][-1]["context"][0]["reply"] == "</script><b>unsafe</b>"


def test_study_does_not_grant_automatic_release():
    data = study.load()
    result = study.audit(data)
    assert result["decision"] == "keep_disabled" and result["review"] == "pending"
    assert result["questions"] == 60 and result["positives"] == 52 and result["gaps"] == 8
    assert result["groups"]["implicit_follow_ups"]["turns"] == 6
    assert result["groups"]["standalone_with_target"]["turns"] == 44
    assert result["groups"]["language_changes"]["turns"] == 2
    assert result["failed"] == ["provider_error"] and result["provider_errors"] == 4
    assert result["citations"] == 45 and result["invalid_citations"] == 0
    assert len(result["missing_lookup"]) == 6
    assert "answers" not in result and "abstentions" not in result
    assert (study.RESULTS.parent / "SK069I-review.html").read_text("utf8") == study.render(data)
    assert json.loads((study.RESULTS.parent / "SK069I-audit.json").read_bytes()) == result


def test_modified_answer_rejected_before_grading(tmp_path):
    for name in ("study.json", "lexical.jsonl", "lexical-direct.jsonl", "examples.json"):
        (tmp_path / name).write_bytes((study.RESULTS / name).read_bytes())
    path = tmp_path / "lexical.jsonl"
    lines = path.read_text("utf8").splitlines()
    lines[0] = json.dumps(json.loads(lines[0]) | {"reply": "changed"})
    path.write_text("\n".join(lines), encoding="utf8")
    with pytest.raises(ValueError, match="Changed SK-06.9I"):
        study.load(tmp_path)


def test_synthetic_grades_are_bound_to_turns_and_do_not_leak_identity():
    plan = study.protocol()
    cases = study.cases_for(plan)
    turns, probes, grades = [], [], {}
    for key, (target, lang, _) in cases.items():
        hits = [target] if target else []
        probes.append(dict(id=key, hits=hits, ms=10))
        turns.append(dict(id=key, reply="synthetic", refs=[f"{target}.{lang}.r1.c01"] if target else [],
                          hits=hits, source="ollama" if target else "fallback", arm="lexical",
                          ms=100, lookup_ms=10, lookup="test", path="signed", language=lang,
                          previous=plan["continue_from"].get(key), ui=lang))
        grades[key] = dict(label="supported" if target else "abstain", language=True,
                           address=True, critical=False, sha256=study.sha256(b"synthetic").hexdigest())
    packet = dict(run="test", lexical=grades, reviewer="testonly-name", independent=True)
    data = plan, turns, probes, {}, "test"
    result = study.audit(data, packet)
    assert result["decision"] == "requires_release_decision" and "testonly-name" not in json.dumps(result)
    grades["switch-end-vi"]["address"] = False
    blocked = study.audit(data, packet)
    assert blocked["decision"] == "keep_disabled" and "address" in blocked["failed"]
    grades["switch-end-vi"]["sha256"] = "changed"
    with pytest.raises(ValueError, match="Unreviewed"):
        study.audit(data, packet)
