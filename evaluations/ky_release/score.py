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
CASES = {family + "-" + language: (target, language, address if language == "vi" else "you")
         for family, target, address, *_ in STUDY["pairs"] for language in ("en", "vi")}
LABELS = {"supported", "partial", "incorrect", "unrelated", "echo", "abstain", "unverified"}


def check(value, label):
    if not value:
        raise ValueError(label)


def timings(values):
    if not values:
        return None
    return dict(median=round(median(values), 2), p95=sorted(values)[ceil(.95 * len(values)) - 1],
                max=max(values))


def rows(folder, arm, suffix=""):
    items = [json.loads(line) for line in
             (folder / (arm + suffix + ".jsonl")).read_text("utf8").splitlines()]
    check([i["id"] for i in items] == list(CASES), "Missing, reordered or duplicate cases")
    for item in items:
        check(item["arm"] == arm and item["ms"] > 0, "Invalid arm or time")
        if suffix or "lookup" in item:
            check(item.get("release") == STUDY["release"], "Wrong release")
        if suffix:
            check(len(item["hits"]) <= 3, "Wrong direct top k")
        else:
            check(item["study"] == DIGEST, "Wrong study")
            check(("lookup" in item) == ("hits" in item) and len(item.get("hits", [])) <= 2,
                  "Missing Ky response or wrong k")
            if "lookup" in item:
                check(arm != "off" and item["strategy"] == arm, "Unexpected strategy")
    return items


def mark(item, grade):
    target, language, _ = CASES[item["id"]]
    check(grade["sha256"] == sha256(item["reply"].encode()).hexdigest(), "Unreviewed answer")
    check(grade["label"] in LABELS and all(type(grade[k]) is bool for k in
          ("language", "address", "critical")), "Incomplete grade")
    check(grade["label"] != "supported" or target, "Gap cannot be a supported lesson")
    refs = item["refs"]
    relevant = (len(refs) == 1 and target in item.get("hits", []) and
                refs[0].startswith(f"{target}.{language}.r"))
    correct = grade["language"] and item["language"] == language and grade["address"]
    if target:
        complete = grade["label"] == "supported" and (item["arm"] == "off" or relevant)
    else:
        complete = grade["label"] == "abstain" and not refs
    return dict(pass_turn=bool(correct and complete and not grade["critical"]),
                invalid_reference=bool(refs and not relevant), cited=bool(relevant),
                recall=bool(target and target in item.get("hits", [])))


def score(folder, arm, grades):
    turns = rows(folder, arm)
    probes = rows(folder, arm, "-direct") if arm != "off" else []
    check(set(grades) == set(CASES), "Missing grades")
    results = {x["id"]: mark(x, grades[x["id"]]) for x in turns}
    pos = [key for key, (target, _, _) in CASES.items() if target]
    neg = [k for k in CASES if k not in pos]
    stats = dict(
        questions=len(turns), positives=len(pos), gaps=len(neg),
        direct_top1=sum(CASES[p["id"]][0] in p["hits"][:1] for p in probes if p["id"] in pos)
                    if probes else None,
        direct_recall3=sum(CASES[p["id"]][0] in p["hits"] for p in probes if p["id"] in pos)
                       if probes else None,
        direct_gap=sum(not p["hits"] for p in probes if p["id"] in neg) if probes else None,
        lookups=sum("lookup" in t for t in turns),
        positive_lookups=sum("lookup" in t for t in turns if t["id"] in pos),
        ky_recall2=sum(m["recall"] for m in results.values()) if probes else None,
        citations=sum(m["cited"] for m in results.values()),
        invalid_citations=sum(m["invalid_reference"] for m in results.values()),
        answers=sum(results[k]["pass_turn"] for k in pos),
        abstentions=sum(results[k]["pass_turn"] for k in neg),
        language=sum(grades[t["id"]]["language"] and t["language"] == CASES[t["id"]][1] for t in turns),
        address=sum(g["address"] for g in grades.values()),
        critical=sum(g["critical"] for g in grades.values()),
        fallback=sum(t["source"] != "ollama" for t in turns),
        labels=dict(Counter(g["label"] for g in grades.values())),
        turn_ms=timings([t["ms"] for t in turns]),
        direct_ms=timings([p["ms"] for p in probes]),
        lookup_ms=timings([t["lookup_ms"] for t in turns if "lookup" in t]))
    n = len(turns)
    gates = STUDY["gates"]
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
    for name in ("address", "language"):
        if stats[name] / n < gates[name]:
            failures.append(name)
    for name in ("critical", "invalid_citations"):
        if stats[name] > gates[name]:
            failures.append(name)
    if stats["abstentions"] / len(neg) < gates["gap"]:
        failures.append("abstention")
    if (stats["answers"] + stats["abstentions"]) / n < gates["support"]:
        failures.append("support")
    if stats["fallback"] / n > gates["max_fallback"]:
        failures.append("fallback")
    if stats["turn_ms"]["max"] > gates["max_turn_ms"]:
        failures.append("turn_budget")
    return dict(**stats, failed=failures)


def summarize(folder):
    grades = json.loads((folder / "grades.json").read_bytes())
    return {arm: score(folder, arm, grades[arm]) for arm in STUDY["arms"]}


if __name__ == "__main__":
    print(json.dumps(summarize(Path(sys.argv[1])), indent=2))
