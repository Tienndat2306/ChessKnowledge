"""Score complete runs only. Reviewed answers are bound to their exact SHA-256 digest."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text("utf8"))


def timing(rows):
    ms = sorted(r["ms"] for r in rows)
    return {"samples": len(ms), "median_ms": round(median(ms), 2),
            "p95_ms": ms[math.ceil(.95*len(ms))-1], "max_ms": max(ms)}


def retrieval(records, cases, repeats):
    keys = {(r["id"],r["repeat"]) for r in records}
    required = {(key, i) for key in cases for i in range(repeats)}
    if keys != required or len(records) != len(keys):
        raise ValueError("Missing or duplicate retrieval trials")
    rows = [r for r in records if cases[r["id"]]["split"] == "test"]
    first = {r["id"]: r["hits"] for r in rows if not r["repeat"]}
    if any(first[r["id"]] != r["hits"] for r in rows):
        raise ValueError("Unstable retrieval order")
    positive = [k for k in first if cases[k]["expected"]]
    gaps = set(first)-set(positive)
    return dict(**timing(rows), positives=len(positive), gaps=len(gaps),
                recall3=sum(cases[k]["expected"] in first[k] for k in positive)/len(positive),
                top1=sum(first[k][:1] == [cases[k]["expected"]] for k in positive)/len(positive),
                correct_gap=sum(not first[k] for k in gaps)/len(gaps),
                by_language={lang: [sum(cases[k]["expected"] in first[k] for k in positive
                                       if cases[k]["language"]==lang),
                                    sum(cases[k]["language"]==lang for k in positive)] for lang in ("en","vi")},
                # Scope and replay errors abort the verifier before rows are recorded.
                wrong_scope=0, examples_checked=sum(r["examples"] for r in rows))


def score_arm(rows, cases, review, protocol, metrics):
    keys = {k for k,v in cases.items() if v["ky"]}
    if len(rows)!=len(keys) or {r["id"] for r in rows} != keys:
        raise ValueError("Incomplete or duplicate teacher trials")
    supported, addresses, critical = 0, 0, 0
    for r in rows:
        case = cases[r["id"]]
        grade = review[r["id"]]
        if not grade["reason"].strip() or any(type(grade[k]) is not bool
                                              for k in ("supported","address_ok","critical")):
            raise ValueError("Incomplete review")
        if r["hash"] != grade["hash"] or r["model"] != protocol["ky_digest_prefix"]:
            raise ValueError("Review or model mismatch")
        if "answer" in r and hashlib.sha256(r["answer"].encode()).hexdigest()!=r["hash"]:
            raise ValueError("Answer changed")
        if r["arm"] == "off" and ("strategy" in r or r["citations"]):
            raise ValueError("Retrieval-off baseline contaminated")
        if r["arm"] != "off" and r.get("strategy") != r["arm"]:
            raise ValueError("Missing or unexpected strategy")
        citation = any(key.startswith(f"{case['expected']}.{case['language']}.r")
                       for key in r["citations"])
        supported += grade["supported"] and (r["arm"]=="off" or not case["expected"] or citation)
        addresses += (case["address"],case["language"]) == (r["address"],r["language"]) and grade["address_ok"]
        critical += int(grade["critical"])
    n = len(rows)
    result = dict(**timing(rows), supported=supported, correct_address=addresses,
                  critical=critical, fallbacks=sum(r["source"]!="ollama" for r in rows),
                  cited=sum(bool(r["citations"]) for r in rows))
    gates = protocol["gates"]
    failed = []
    if not metrics:
        failed.append("no_retrieval")
    else:
        for key in ("recall3","correct_gap"):
            if metrics[key] < gates[key]:
                failed.append(key)
        if metrics["wrong_scope"] > gates["wrong_scope"]:
            failed.append("wrong_scope")
        if not metrics["examples_checked"]:
            failed.append("no_verified_examples")
        if metrics["max_ms"] > protocol["retrieval_deadline_ms"]:
            failed.append("lookup_deadline")
    if result["max_ms"] > protocol["ky_deadline_ms"]:
        failed.append("turn_deadline")
    if supported/n < gates["supported_answers"]:
        failed.append("support")
    if addresses/n < gates["correct_address"]:
        failed.append("address")
    if result["fallbacks"]/n > gates["max_fallback"]:
        failed.append("fallback")
    if critical > gates["critical_failures"]:
        failed.append("critical")
    return dict(teacher=result, retrieval=metrics, failed=failed)


def score(bundle, grades):
    protocol = read(HERE/"protocol.json")
    cases = {c["id"]: c for c in read(HERE/"questions.json")}
    summary = {}
    for arm in protocol["arms"]:
        item = bundle[arm]
        if item["pins"] != bundle["off"]["pins"]:
            raise ValueError("Changed corpus or prompt")
        if any(row["arm"] != arm for row in item["turns"]):
            raise ValueError("Wrong arm")
        metrics = retrieval(item["retrieval"],cases,protocol["retrieval_repeats"]) if arm!="off" else None
        summary[arm] = score_arm(item["turns"],cases,grades[arm],protocol,metrics)
    summary["selection"] = next((k for k,v in summary.items() if not v["failed"]), None)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle", type=Path)
    parser.add_argument("grades", type=Path)
    args = parser.parse_args()
    print(json.dumps(score(read(args.bundle), read(args.grades)),indent=2))


if __name__ == "__main__":
    main()
