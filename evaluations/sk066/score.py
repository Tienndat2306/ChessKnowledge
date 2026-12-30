"""Offline SK-06.6 scoring from measurements and answer-specific reviewer decisions."""
import argparse
import json
import math
from pathlib import Path
import re
from statistics import median

from .study import ARMS, POLICY, ROOT, digest, inputs, questions

ARCHIVE = ROOT.parent / "results/sk066"
CATALOG_SHA = "e10307c81b7e8d080aa25091bb355451e8eed48c716d7ddd144bfa1a0b0dc80c"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def timing(samples):
    for ms in samples:
        require(type(ms) in (float, int) and math.isfinite(ms) and ms >= 0, "Invalid timing")
    return dict(median_ms=round(median(samples), 3),
                p95_ms=sorted(samples)[math.ceil(0.95 * len(samples)) - 1],
                max_ms=max(samples))


def validate(data, grades, cases):
    require(data["inputs"] == inputs(), "Study inputs changed")
    keys = {q["id"] for q in cases}
    require(len(keys) == len(cases) == data["parity"] and set(data["rows"]) == keys,
            "Incomplete parity or measurements")
    require(all(set(arms) == set(POLICY["arms"]) for arms in data["rows"].values()), "Missing arm")
    answers = {q["id"] + "/" + arm for q in cases if q["answer"] for arm in ARMS}
    require(set(grades) == answers == set(data["answers"]), "Incomplete answer grades")
    for key, grade in grades.items():
        record = data["answers"][key]
        require(re.fullmatch("[a-f0-9]{64}", grade["sha256"]) and grade["sha256"] == record["sha256"],
                "Answer hash mismatch " + key)
        require(all(type(grade[k]) is bool for k in
                    ("correct", "address", "language", "abstain", "citation", "critical"))
                and grade["note"].strip(), "Incomplete grade")
        require(not (grade["correct"] and (grade["critical"] or grade["abstain"])),
                "Contradictory grade")
        case, arm = key.split("/")
        empty = not data["rows"][case][arm]["ids"]
        require((record["mode"] == "fallback") == (empty and arm != "off"), "Fallback mismatch")
        require(record["mode"] != "fallback" or grade["abstain"], "Expected abstention")
    catalogs = data["catalog"]
    require(digest(json.dumps(catalogs, sort_keys=True).encode()) == CATALOG_SHA,
            "Catalog differs from verified snapshot")
    require(set(catalogs) == {"en", "vi"} and len(catalogs["en"]) == 112
            and catalogs["en"].keys() == catalogs["vi"].keys(), "Unexpected catalog")
    for q in cases:
        arms = data["rows"][q["id"]]
        catalog = catalogs[q["lang"]]
        require(q["target"] is None or q["target"] in catalog, "Missing target")
        for arm, result in arms.items():
            ids = result["ids"]
            require(len(result["ms"]) == POLICY["repeats"], "Incomplete repeats")
            timing(result["ms"])
            require(len(set(ids)) == len(ids) <= POLICY["top_k"] and (arm != "off" or not ids),
                    "Invalid ranking")
            for key in ids:
                require(key in catalog and catalog[key]["source"] and catalog[key]["chunk"]
                        and (arm != "active" or catalog[key]["live"]), "Invalid result scope")


def rank(q, row):
    return row["ids"].index(q["target"]) + 1 if q["target"] in row["ids"] else 0


def retrieval(data, cases, arm):
    rows = [(q, data["rows"][q["id"]][arm]) for q in cases]
    ranks = [rank(q, row) for q, row in rows if q["target"]]
    gaps = [row for q, row in rows if not q["target"]]
    hits = [data["catalog"][q["lang"]][key] for q, row in rows for key in row["ids"]]
    wrong_scope = sum(not data["catalog"][q["lang"]][key]["chunk"].startswith(
        f"{key}.{q['lang']}.r") for q, row in rows for key in row["ids"])
    # All returned hits were compared to the original language, source and replayed
    # example at collection time. An invalid hit aborts measurement before scoring.
    return dict(positives=len(ranks), top1=ranks.count(1), top3=sum(bool(r) for r in ranks),
                mrr=round(sum(1 / r for r in ranks if r) / len(ranks), 4),
                gaps=len(gaps), refused=sum(not row["ids"] for row in gaps),
                misses=sum(not row["ids"] for q, row in rows if q["target"]),
                hits=len(hits), examples=sum(h["example"] for h in hits), wrong_scope=wrong_scope,
                latency=timing([ms for _, row in rows for ms in row["ms"]]))


def generation(data, grades, cases, arm):
    counts = dict(total=0, positives=0, correct=0, supported=0, gaps=0, abstained=0, address=0,
                  language=0, citations=0, attempted=0, fallback=0, critical=0, truncated=0)
    samples = []
    for q in cases:
        if not q["answer"]:
            continue
        key = q["id"] + "/" + arm
        answer, g = data["answers"][key], grades[key]
        top = rank(q, data["rows"][q["id"]][arm]) == 1
        samples.append(answer["ms"])
        counts["total"] += 1
        for feature in ("address", "language", "critical"):
            counts[feature] += g[feature]
        counts["truncated"] += answer["mode"] == "length"
        counts["fallback"] += answer["mode"] == "fallback"
        if not g["abstain"]:
            counts["attempted"] += 1
            counts["citations"] += top and g["citation"] and g["correct"]
        if q["target"]:
            counts["positives"] += 1
            counts["correct"] += g["correct"]
            counts["supported"] += (top and g["correct"] and g["citation"] and g["language"]
                                    and g["address"] and answer["mode"] == "stop")
        else:
            counts["gaps"] += 1
            counts["abstained"] += g["abstain"]
    return dict(counts, latency=timing(samples))


def score(data, grades):
    cases = list(questions())
    validate(data, grades, cases)
    test = [q for q in cases if q["split"] == "test"]
    lookup = [q for q in cases if q["split"] == "lookup"]
    result = {}
    for arm in POLICY["arms"]:
        metrics = result[arm] = dict(test=retrieval(data, test, arm),
                                     lookup=retrieval(data, lookup, arm))
        for lang in ("en", "vi"):
            metrics[lang] = retrieval(data, [q for q in test if q["lang"] == lang], arm)
        if arm != "active":
            metrics["answers"] = generation(data, grades, test, arm)
        if arm in ("lexical", "hybrid"):
            r, a = metrics["test"], metrics["answers"]
            # Invalid scope or illegal examples abort the run. Require nonempty evidence.
            gates = dict(recall3=r["top3"] / r["positives"], correct_gap=r["refused"] / r["gaps"],
                         wrong_scope=r["wrong_scope"], correct_examples=r["examples"] / max(1, r["hits"]),
                         retrieval_p95_ms=r["latency"]["p95_ms"],
                         supported_answers=a["supported"] / a["positives"],
                         language=a["language"] / a["total"], correct_address=a["address"] / a["total"],
                         max_fallback=a["fallback"] / a["total"], critical_failures=a["critical"],
                         citation_integrity=a["citations"] / max(1, a["attempted"]),
                         answer_budget_ms=a["latency"]["max_ms"])
            upper = {"wrong_scope", "retrieval_p95_ms", "max_fallback", "critical_failures",
                     "answer_budget_ms"}
            require(gates.keys() == POLICY["gates"].keys(), "Gate definition changed")
            metrics["failed"] = [k for k, bound in POLICY["gates"].items()
                                 if (gates[k] > bound if k in upper else gates[k] < bound)]
    return result


def read(folder=ARCHIVE):
    return tuple(json.loads((folder / (name + ".json")).read_text("utf8"))
                 for name in ("measurements", "grades"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, default=ARCHIVE, nargs="?")
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    summary = score(*read(args.folder))
    if args.save:
        (args.folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", "utf8")
    for name, item in summary.items():
        print(name, item["test"], item.get("answers"), item.get("failed"))
