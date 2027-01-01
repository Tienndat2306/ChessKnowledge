"""Score synthetic turns against a frozen protocol and answer-bound reviewer labels."""
from collections import Counter
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
STUDY = json.loads((HERE / "study.json").read_bytes())
DIGEST = sha256((HERE / "study.json").read_text("utf8").encode()).hexdigest()


def cases_for(study):
    return {family + "-" + language: (target, language, address if language == "vi" else "you")
            for family, target, address, *_ in study["pairs"] for language in ("en", "vi")}


CASES = cases_for(STUDY)
LABELS = {"supported", "partial", "incorrect", "unrelated", "echo", "abstain", "unverified"}


def check(value, label):
    if not value:
        raise ValueError(label)


def timings(values):
    if not values:
        return None
    return dict(median=round(median(values), 2), p95=sorted(values)[ceil(.95 * len(values)) - 1],
                max=max(values))


def rows(folder, arm, suffix="", *, study=STUDY, digest=DIGEST):
    items = [json.loads(line) for line in
             (folder / (arm + suffix + ".jsonl")).read_text("utf8").splitlines()]
    check([i["id"] for i in items] == list(cases_for(study)), "Missing, reordered or duplicate cases")
    for item in items:
        check(item["arm"] == arm and item["ms"] > 0, "Invalid arm or time")
        if suffix or "lookup" in item:
            check(item.get("release") == study["release"], "Wrong release")
        if suffix:
            check(len(item["hits"]) <= 3, "Wrong direct top k")
        else:
            check(item["study"] == digest, "Wrong study")
            check(("lookup" in item) == ("hits" in item) and len(item.get("hits", [])) <= 2,
                  "Missing Ky response or wrong k")
            if "lookup" in item:
                check(arm != "off" and item["strategy"] == arm, "Unexpected strategy")
    return items


def mark(item, grade, cases=CASES):
    target, language, _ = cases[item["id"]]
    refs = item["refs"]
    relevant = (len(refs) == 1 and target in item.get("hits", []) and
                refs[0].startswith(f"{target}.{language}.r"))
    technical = dict(invalid_reference=bool(refs and not relevant), cited=bool(relevant),
                     recall=bool(target and target in item.get("hits", [])))
    if grade is None:
        return technical
    check(grade["sha256"] == sha256(item["reply"].encode()).hexdigest(), "Unreviewed answer")
    check(grade["label"] in LABELS and all(type(grade[k]) is bool for k in
          ("language", "address", "critical")), "Incomplete grade")
    check(grade["label"] != "supported" or target, "Gap cannot be a supported lesson")
    correct = grade["language"] and item["language"] == language and grade["address"]
    if target:
        complete = grade["label"] == "supported" and (item["arm"] == "off" or relevant)
    else:
        complete = grade["label"] == "abstain" and not refs
    return dict(**technical, pass_turn=bool(correct and complete and not grade["critical"]))


def score(folder, arm, grades, *, study=STUDY, digest=DIGEST):
    turns = rows(folder, arm, study=study, digest=digest)
    probes = rows(folder, arm, "-direct", study=study, digest=digest) if arm != "off" else []
    return measure(turns, probes, study, grades)


def measure(turns, probes, study, grades):
    cases = cases_for(study)
    if grades is not None:
        check(set(grades) == set(cases), "Missing grades")
        check(all(isinstance(g, dict) for g in grades.values()), "Incomplete grade")
    results = {x["id"]: mark(x, grades[x["id"]] if grades is not None else None, cases) for x in turns}
    pos = [key for key, (target, _, _) in cases.items() if target]
    neg = [k for k in cases if k not in pos]
    stats = dict(
        questions=len(turns), positives=len(pos), gaps=len(neg),
        direct_top1=sum(cases[p["id"]][0] in p["hits"][:1] for p in probes if p["id"] in pos)
                    if probes else None,
        direct_recall3=sum(cases[p["id"]][0] in p["hits"] for p in probes if p["id"] in pos)
                       if probes else None,
        direct_gap=sum(not p["hits"] for p in probes if p["id"] in neg) if probes else None,
        lookups=sum("lookup" in t for t in turns),
        positive_lookups=sum("lookup" in t for t in turns if t["id"] in pos),
        ky_recall2=sum(m["recall"] for m in results.values()) if probes else None,
        citations=sum(m["cited"] for m in results.values()),
        invalid_citations=sum(m["invalid_reference"] for m in results.values()),
        fallback=sum(t["source"] != "ollama" for t in turns),
        turn_ms=timings([t["ms"] for t in turns]),
        direct_ms=timings([p["ms"] for p in probes]),
        lookup_ms=timings([t["lookup_ms"] for t in turns if "lookup" in t]))
    n = len(turns)
    gates = study["gates"]
    failures = []
    if not probes:
        failures.append("control_only")
    else:
        if stats["direct_recall3"] / len(pos) < gates["recall"]:
            failures.append("direct_recall")
        if stats["direct_gap"] / len(neg) < gates["gap"]:
            failures.append("direct_gap")
        if stats["ky_recall2"] / len(pos) < gates["recall"]:
            failures.append("ky_recall")
        if not stats["lookup_ms"] or max(stats["lookup_ms"]["p95"], stats["direct_ms"]["p95"]) > gates["lookup_p95_ms"]:
            failures.append("lookup_latency")
    budget_failures = []
    split = "max_answerable_fallback" in gates
    if split:
        check(pos and neg and "max_fallback" not in gates, "Invalid split protocol")
        stats.update(
            fallback_on_answerable=sum(t["source"] != "ollama" for t in turns if t["id"] in pos),
            fallback_on_gaps=sum(t["source"] != "ollama" for t in turns if t["id"] in neg),
            provider_errors=sum("provider_error" in t for t in turns),
        )
        if stats["fallback_on_answerable"] / len(pos) > gates["max_answerable_fallback"]:
            budget_failures.append("answerable_fallback")
        if stats["provider_errors"]:
            failures.append("provider_error")
        # Before review, citations only bound how many answers could pass.
        supported = (sum(results[k]["pass_turn"] for k in pos) if grades is not None
                     else stats["citations"] if probes else len(pos))
        if supported / len(pos) < gates["answer_support"]:
            failures.append("answer_support")
    elif stats["fallback"] / n > gates["max_fallback"]:
        budget_failures.append("fallback")
    if stats["turn_ms"]["max"] > gates["max_turn_ms"]:
        budget_failures.append("turn_budget")
    invalid = stats["invalid_citations"] > gates["invalid_citations"]
    if grades is None:
        if invalid:
            failures.append("invalid_citations")
        # With mandatory citations, an uncited positive cannot pass even under ideal grading.
        ceiling = stats["citations"] + sum(not t["refs"] for t in turns if t["id"] in neg)
        if probes and ceiling / n < gates["support"]:
            failures.append("support")
        return dict(**stats, max_supported_turns=ceiling if probes else n, failed=failures + budget_failures)
    stats.update(
        answers=sum(results[k]["pass_turn"] for k in pos),
        abstentions=sum(results[k]["pass_turn"] for k in neg),
        language=sum(grades[t["id"]]["language"] and t["language"] == cases[t["id"]][1] for t in turns),
        address=sum(g["address"] for g in grades.values()),
        critical=sum(g["critical"] for g in grades.values()),
        labels=dict(Counter(g["label"] for g in grades.values())))
    for name in ("address", "language"):
        if stats[name] / n < gates[name]:
            failures.append(name)
    if stats["critical"] > gates["critical"]:
        failures.append("critical")
    if invalid:
        failures.append("invalid_citations")
    if stats["abstentions"] / len(neg) < gates["gap"]:
        failures.append("abstention")
    if (stats["answers"] + stats["abstentions"]) / n < gates["support"]:
        failures.append("support")
    return dict(**stats, failed=failures + budget_failures)


def summarize(folder):
    grades = json.loads((folder / "grades.json").read_bytes())
    return {arm: score(folder, arm, grades[arm]) for arm in STUDY["arms"]}


if __name__ == "__main__":
    print(json.dumps(summarize(Path(sys.argv[1])), indent=2))
