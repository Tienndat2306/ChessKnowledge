"""Compare the frozen SK-06.9I run and the SK-06.9J regression, without reviewer labels."""
import argparse
from hashlib import sha256
import json

from . import sk069i
from .heldout import ROOT, digest, validate_rows
from .score import check, mark, cases_for, rows

SNAPSHOT = ROOT / "docs/SK069J-snapshot.json"
PILOT = ROOT / "docs/SK069J-pilot.json"
RESULTS = ROOT / "evaluations/results/SK069J-regression"
REPORT = RESULTS.parent / "SK069J-audit.json"
RUN = "dba0d7621487210cd96c4f6e86e29eaf58bad9e2859c21083a41d290856fcf4b"


def plan(snapshot=SNAPSHOT):
    baseline = sk069i.protocol()
    pins = json.loads(snapshot.read_bytes())
    check(pins["release"] == baseline["release"] and pins["knowledge"] == baseline["knowledge"],
          "The regression must use the original release and retrieval image")
    check(set(pins) == {"release", "knowledge", "backend"}, "Invalid snapshot")
    return baseline | pins | dict(id="sk069j-regression",
                                  protocol="Regression on the previously seen SK-06.9I prompts. " + baseline["protocol"])


def check_plan(candidate):
    check(candidate == plan(), "The SK-06.9I protocol or SK-06.9J snapshot changed")


def load():
    manifest = RESULTS / "study.json"
    study = json.loads(manifest.read_bytes())
    check_plan(study)
    turns, probes = [rows(RESULTS, "lexical", suffix, study=study, digest=digest(manifest))
                     for suffix in ("", "-direct")]
    sk069i.validate_threads(study, turns)
    validate_rows(study, turns, probes, "SK069E")
    examples = sk069i.load()[3]
    files = [manifest, RESULTS / "lexical-direct.jsonl", RESULTS / "lexical.jsonl", sk069i.RESULTS / "examples.json"]
    run = sha256("".join(digest(path) for path in files).encode()).hexdigest()
    check(run == RUN, "Changed SK-06.9J turns, probes or evidence")
    return study, turns, probes, examples, run


def compare(data):
    before = sk069i.load()
    original = sk069i.audit(before)
    current = sk069i.audit(data)
    cases = cases_for(data[0])

    def cited(turns):
        return {row["id"] for row in turns if mark(row, None, cases)["cited"]}

    old, new = cited(before[1]), cited(data[1])
    keys = ("run", "citations", "provider_errors", "ky_recall2", "invalid_citations",
            "fallback_on_answerable", "fallback_on_gaps", "turn_ms", "lookup_ms")
    return current | dict(regression_only=True, review="not_applicable", decision="keep_disabled",
                          baseline={key: original[key] for key in keys},
                          recovered_citations=sorted(new - old), lost_citations=sorted(old - new))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="Write the mechanical comparison only")
    args = parser.parse_args()
    text = json.dumps(compare(load()), indent=2, ensure_ascii=False)
    if args.export:
        REPORT.write_text(text + "\n", encoding="utf8", newline="\n")
    print(text)
