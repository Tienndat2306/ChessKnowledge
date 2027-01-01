"""Final Master Ky acceptance on unseen prompts and the frozen personal pilot."""
import argparse
from collections import Counter
import json
from pathlib import Path

from . import sk069i
from .acceptance import read_review
from .heldout import ROOT, digest
from .score import check

MANIFEST = Path(__file__).with_name("sk069k.json")
RESULTS = ROOT / "evaluations/results/SK069K"
SNAPSHOT = ROOT / "docs/SK069J-pilot.json"
CANDIDATE = ROOT / "docs/SK069K-candidate.json"
REPLAY = RESULTS.parent / "SK069K-regression"
REPLAY_RUN = "3efcf54e10f4f0fe4645852804e71034fbcef2bc96f1507276bff0e3c5d91bc1"
BANK = "4ade9b7517c7ff2c8c138a83f14911c102a6635d621bd9cdf64474fc61411185"
INVENTORY = "4163e614b7cd7af6a4043de80b3041f0f081055ece0a8b103518bfbfc5f9f595"
RUN = "444b2cdf9b80d91ac85d7583e4272ea79b28bf7a1cc52e82a60d0454338cbef7"


def validate_protocol(study):
    check(digest(ROOT / "docs/SK069E-release.csv") == INVENTORY, "Changed release inventory")
    previous = (sk069i.MANIFEST, RESULTS.parent / "SK069J-regression/study.json")
    sk069i.validate_protocol(study, snapshot=SNAPSHOT, additional=previous)


def protocol():
    check(digest(MANIFEST) == BANK, "Changed SK-06.9K protocol")
    study = json.loads(MANIFEST.read_bytes())
    validate_protocol(study)
    return study


def load(folder=RESULTS):
    return sk069i.load(folder, bank=protocol(), expected_run=RUN, phase="SK-06.9K")


def replay_protocol():
    baseline = protocol()
    pins = json.loads(CANDIDATE.read_bytes())
    check(set(pins) == {"knowledge", "backend", "release"}
          and all(pins[k] == baseline[k] for k in ("knowledge", "release"))
          and pins["backend"] != baseline["backend"], "Expected only a new backend")
    return baseline | pins | dict(id="sk069k-regression", protocol="Regression only. " + baseline["protocol"])


def context_failures(groups):
    required = {"implicit_follow_ups": 6, "language_changes": 2}
    return [name for name, n in required.items()
            if groups[name]["turns"] != n or groups[name].get("cited", 0) != n]


def release_check(failed, review):
    scopes = Counter(row["scope"] for row in sk069i.inventory().values())
    blockers = []
    if failed:
        blockers.append("acceptance")
    if review != "graded":
        blockers.append("independent_review")
    # This frozen release is exclusively for local and demo use. A new scope
    # needs its own reviewed release, inventory and acceptance results.
    blockers.extend(["release_scope", "owner_decision"])
    return dict(scope_pairs=dict(scopes), blockers=blockers, decision="keep_disabled")


def audit(data, packet=None):
    result = sk069i.audit(data, packet)
    result["failed"].extend(context_failures(result["groups"]))
    result.update(release_check(result["failed"], result["review"]))
    result["regression_only"] = data[0]["id"] == "sk069k-regression"
    if result["regression_only"]:
        baseline = sk069i.audit(load())
        result["baseline_run"] = baseline["run"]
        old, new = set(baseline["missing_target"]), set(result["missing_target"])
        result["recovered_citations"] = sorted(old - new)
        result["lost_citations"] = sorted(new - old)
        result["blockers"].append("fresh_evaluation")
    return result


def render(data):
    if data[0]["id"] == "sk069k-regression":
        return sk069i.render(data, phase="SK-06.9K · Bản sửa", download="sk069k-grades.json")
    return sk069i.render(data, phase="SK-06.9K · Lần đầu", download="sk069k-initial-grades.json")


def load_replay():
    return sk069i.load(REPLAY, bank=replay_protocol(), expected_run=REPLAY_RUN,
                        phase="SK-06.9K regression", evidence=RESULTS / "examples.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true", help="Use the candidate regression instead of the original")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--grades", type=Path, help="Independent grades exported from the matching form")
    group.add_argument("--export", action="store_true", help="Export blank form and ungraded audit")
    group.add_argument("--examples-from", help="Read public examples from demo PostgreSQL once")
    args = parser.parse_args()
    try:
        if args.examples_from and args.replay:
            parser.error("The regression reuses frozen examples from the initial run")
        if args.examples_from:
            sk069i.extract_examples(args.examples_from, study=protocol(), folder=RESULTS)
            return
        data = load_replay() if args.replay else load()
        result = audit(data, read_review(args.grades) if args.grades else None)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    report = json.dumps(result, indent=2, ensure_ascii=False)
    if args.export:
        for name, content in (("review.html", render(data)), ("audit.json", report + "\n")):
            folder = REPLAY if args.replay else RESULTS
            (folder.parent / (folder.name + "-" + name)).write_text(content, encoding="utf8", newline="\n")
    print(report)


if __name__ == "__main__":
    main()
