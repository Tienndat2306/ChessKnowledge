"""Audit a frozen SK-06.9D or SK-06.9E run, with or without an external review."""
import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path

from .score import STUDY, cases_for, check, measure, rows

ROOT = Path(__file__).resolve().parents[2]
RUNS = {
    "first": ("ky_heldout", "c496827101d8f42daf045827291a15fce540db826744dbe54c2180003c878226"),
    "second": ("ky_heldout_2", "6a64a30419c4c9b83eeba33c1250f781c29d58fcf69dbce2658cc9fc7a57b798"),
    "followup": ("ky_sk069e", "67d434c34675fbfc94c6ac122711429fe1e61bc965e04078a20bd3138081d503"),
    "replay1": ("ky_sk069e_replay1", "3be296f0cbb497c82d737837f6893a74641ed89c272bfd5c37d7edb909a95606"),
    "replay2": ("ky_sk069e_replay2", "00619848750732f5711ba70726188760acf5aceea237d3e54790afdb83c6cbe3"),
}


def digest(path):
    return sha256(path.read_text(encoding="utf8").encode()).hexdigest()


def load_run(folder):
    manifest = folder / "study.json"
    study = json.loads(manifest.read_bytes())
    fingerprint = digest(manifest)
    followup = study["id"].startswith("sk069e-")
    snapshot = "SK069E" if followup else "SK069D"
    inventory = "SK069E" if followup else "SK069B"
    pins = json.loads((ROOT / f"docs/{snapshot}-snapshot.json").read_bytes())
    check(all(study[k] == v for k, v in pins.items()) and study["gates"] == STUDY["gates"], "Unexpected snapshot")
    turns, probes = [rows(folder, "lexical", suffix, study=study, digest=fingerprint)
                     for suffix in ("", "-direct")]
    validate_rows(study, turns, probes, inventory)
    run = sha256("".join(digest(folder / name) for name in
                        ("study.json", "lexical.jsonl", "lexical-direct.jsonl")).encode()).hexdigest()
    check(run in {entry[1] for entry in RUNS.values()}, "Changed protocol, probes or replies")
    return study, turns, probes, run


def validate_rows(study, turns, probes, inventory):
    cases = cases_for(study)
    with (ROOT / f"docs/{inventory}-release.csv").open(encoding="utf8") as stream:
        active = {r["concept"]: r for r in csv.DictReader(stream) if r["active_editions"] == "2"}
    for i, turn in enumerate(turns):
        _, lang, _ = cases[turn["id"]]
        check(turn["path"] == ("guest" if i < 12 else "signed"), "Wrong session route")
        check(turn["language"] == lang and turn["reply"].strip(), "Missing or mislocalized answer")
        for item in ((turn, probes[i]) if probes else (turn,)):
            hits = item.get("hits", [])
            check(isinstance(hits, list) and len(set(hits)) == len(hits)
                  and all(key in active for key in hits), "Unpublished or duplicate result")
            check(math.isfinite(item["ms"]), "Invalid time")
        if "lookup" in turn:
            check(0 < turn["lookup_ms"] < math.inf, "Invalid lookup time")
        valid = {f"{key}.{lang}.r{active[key][lang + '_revision']}.c01" for key in turn.get("hits", [])}
        check(isinstance(turn["refs"], list) and set(turn["refs"]) <= valid, "Unverified revision")


def audit(folder, packet=None):
    study, turns, probes, run = load_run(folder)
    grades = None
    if packet is not None:
        # The original first-round form exported only the lexical object.
        legacy = study["id"] == "sk069d-heldout" and set(packet) == {"lexical"}
        check(legacy or packet.get("run") == run, "Review belongs to another run")
        grades = packet.get("lexical")
        check(isinstance(grades, dict) and all(isinstance(g, dict) and
              {"label", "sha256", "language", "address", "critical"} <= g.keys()
              for g in grades.values()), "Incomplete grades")
    stats = measure(turns, probes, study, grades)
    return dict(study=study["id"], run=run, release=study["release"],
                review="graded" if grades is not None else "pending",
                decision="keep_disabled" if grades is None or stats["failed"] else "requires_release_decision",
                **stats)


def unique_fields(items):
    check(len(dict(items)) == len(items), "Duplicate grade or field")
    return dict(items)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=RUNS)
    parser.add_argument("--grades", type=Path)
    args = parser.parse_args()
    folder = ROOT / "evaluations/results" / RUNS[args.name][0]
    packet = None
    if args.grades:
        packet = json.loads(args.grades.read_bytes(), object_pairs_hook=unique_fields)
        check(isinstance(packet, dict), "Expected exported review object")
    result = audit(folder, packet)
    check(result["run"] == RUNS[args.name][1], "Wrong round")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
