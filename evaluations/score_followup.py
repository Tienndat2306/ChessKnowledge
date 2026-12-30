"""Score SK-04.1F separately from the original experiment and from known lessons."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from .followup import ROOT, STUDY, read
from .score import retrieval, score_arm, timing


def validate_pins(pins):
    required = {"evaluations/" + name for name in ("run.py", "ky.py", "score.py", "hybrid.py",
                "model.py", "followup.py", "corpus.json", "v2/protocol.json", "v2/questions.json", "v2/corpus.json")}
    required.update("coach/" + f + ".py" for f in ("chat", "ky", "intent", "ky_prompt", "ky_support"))
    if not required <= pins.keys():
        raise ValueError("Incomplete study pins")
    # Only open known study files. Production sources and the adjacent checkout
    # can legitimately move on after the measurements were taken.
    for path in ("evaluations/v2/protocol.json", "evaluations/v2/questions.json", "evaluations/v2/corpus.json"):
        if pins[path] != hashlib.sha256((ROOT/path).read_bytes().replace(b"\r\n", b"\n")).hexdigest():
            raise ValueError("Changed study input")


def regression_metrics(rows, cases):
    # All regression cases have positive targets. There is no gap denominator.
    trials = [r for r in rows if r["id"] in cases]
    hits = {r["id"]: r["hits"] for r in trials if not r["repeat"]}
    if any(hits[r["id"]] != r["hits"] for r in trials):
        raise ValueError("Unstable regression retrieval")
    return dict(**timing(trials), positives=len(hits),
                retrieved=sum(cases[k]["expected"] in found for k, found in hits.items()),
                first=sum(found[:1] == [cases[k]["expected"]] for k, found in hits.items()),
                examples_checked=sum(r["examples"] for r in trials))


def validate_turns(arm, item, grades, cases):
    if set(grades) != {key for key, c in cases.items() if c["ky"]}:
        raise ValueError("Unexpected or missing grades")
    for row in item["turns"]:
        key = row["id"]
        if key not in grades or row["arm"] != arm:
            raise ValueError("Unexpected turn")
        case = cases[key]
        refs = row["citations"]
        if len(refs) > 1 or (refs and row["source"] != "ollama"):
            raise ValueError("Invalid citation count or source")
        if refs and refs[0] not in {f"{concept}.{case['language']}.r1.c01" for concept in row.get("hits", [])}:
            raise ValueError("Citation outside the observed hits")
        if not case["expected"] and grades[key]["supported"] and refs:
            raise ValueError("A gap cannot be supported by an unrelated citation")
    if any(not math.isfinite(r["ms"]) or r["ms"] < 0 for r in item["turns"] + item.get("retrieval", [])):
        raise ValueError("Invalid measurement")


def score(bundle, grades):
    protocol = read(STUDY / "protocol.json")
    cases = {c["id"]: c for c in read(STUDY / "questions.json")}
    test = {key: c for key, c in cases.items() if c["split"] == "test"}
    known = {key: c for key, c in cases.items() if c["split"] == "regression"}
    if set(bundle) != set(protocol["arms"]) or set(grades) != set(bundle):
        raise ValueError("Incorrect arms")
    validate_pins(bundle["off"]["pins"])
    summary = {"protocol": protocol["id"]}
    for arm in protocol["arms"]:
        item = bundle[arm]
        if (item["pins"] != bundle["off"]["pins"] or item["protocol"] != protocol["id"]
                or item["ollama_image"] != protocol["ollama_image"]):
            raise ValueError("Protocol or environment changed")
        validate_turns(arm, item, grades[arm], cases)
        metrics = regression = None
        if arm != "off":
            rows = item["retrieval"]
            if not item["release"] or any(len(r["hits"]) > 3 or len(set(r["hits"])) != len(r["hits"])
                                          or not 0 <= r["examples"] <= len(r["hits"]) for r in rows):
                raise ValueError("Invalid retrieval row")
            metrics = retrieval(rows, cases, protocol["retrieval_repeats"])
            regression = regression_metrics(rows, known)
        elif "retrieval" in item:
            raise ValueError("Contaminated baseline")
        fresh = [r for r in item["turns"] if r["id"] in test]
        old = [r for r in item["turns"] if r["id"] in known]
        primary = score_arm(fresh, test, grades[arm], protocol, metrics)
        # An appropriate refusal counts toward support but is still a fallback.
        # Report positive questions separately so gaps cannot hide a coverage loss.
        positive = {k: v for k, v in test.items() if v["ky"] and v["expected"]}
        answered = [r for r in fresh if r["id"] in positive]
        positive_scores = score_arm(answered, positive, grades[arm], protocol, None)["teacher"]
        primary["coverage"] = dict(positives=len(positive), supported=positive_scores["supported"],
                                   gaps=len(fresh)-len(positive),
                                   correct_abstentions=primary["teacher"]["supported"]-positive_scores["supported"])
        teacher = score_arm(old, known, grades[arm], protocol, None)["teacher"]
        if (teacher["supported"] != len(old) or teacher["correct_address"] != len(old)
                or teacher["critical"] or teacher["max_ms"] > protocol["ky_deadline_ms"]):
            primary["failed"].append("regression")
        for lang in ("en", "vi"):
            subset = {k: v for k, v in test.items() if v["language"] == lang}
            responses = [r for r in fresh if r["id"] in subset]
            primary.setdefault("by_language", {})[lang] = score_arm(
                responses, subset, grades[arm], protocol, None)["teacher"]
        primary["regression"] = dict(teacher=teacher, retrieval=regression)
        summary[arm] = primary
    summary["numeric_candidate"] = next((a for a in protocol["arms"] if not summary[a]["failed"]), None)
    # A numerical score never authorizes promotion or verifies human independence.
    summary["release_authorized"] = False
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("measurements", type=Path)
    parser.add_argument("grades", type=Path)
    args = parser.parse_args()
    print(json.dumps(score(read(args.measurements), read(args.grades)), indent=2))
