"""SK-06.9N personal trial. Reuse retrieval IDs only, never earlier prompts."""
import json

from . import sk069i, sk069k, sk069l
from .heldout import ROOT, digest
from .score import check, measure

MANIFEST = sk069i.MANIFEST.with_name("sk069n.json")
SNAPSHOT = ROOT / "docs/SK069N-snapshot.json"
RESULTS = sk069i.RESULTS.parent / "SK069N"
RUN = "f3655a2aceae05c08de8421b8e800bfe1b56e165019630bc188211b7df4e87f8"
BANK = "d356690fb05f4f28af480defae15209fad98498ef60da9b86a786db2d1691b1f"


def protocol():
    check(digest(MANIFEST) == BANK, "Changed trial protocol")
    study = json.loads(MANIFEST.read_bytes())
    previous = [sk069i.MANIFEST, sk069k.MANIFEST, sk069k.REPLAY / "study.json",
                RESULTS.parent / "SK069J-regression/study.json"]
    previous.extend(v[0] for v in sk069l.BUILDS.values())
    sk069i.validate_protocol(study, snapshot=SNAPSHOT, additional=previous, reuse_retrieval_ids=True)
    docs = sk069l.members(sk069l.inventory())
    check(len(docs) == study["editions"] and all(not t or t + ".en" in docs
          for _, t, *_ in study["pairs"]), "Unexpected scope")
    return study


def load():
    data = sk069i.load(RESULTS, bank=protocol(), expected_run=RUN, phase="SK-06.9N")
    docs = sk069l.members(sk069l.inventory())
    for row in data[1] + data[2]:
        check(all(hit + ".en" in docs for hit in row.get("hits", [])), "Out-of-scope result")
    return data


def audit(data, ai=None):
    study, turns, probes, _, run = data
    result = sk069i.audit(data)
    failures = sk069k.context_failures(result["groups"])
    result["address_mismatches"] = sk069l.address_mismatches(study, turns)
    if result["address_mismatches"]:
        failures.append("address")
    result["failed"].extend(failures)
    result.update(decision="personal_trial_only", player_rollout=False, review="independent_review_pending")
    if ai is not None:
        check(ai["run"] == run and ai["independent"] is False, "Wrong AI assessment")
        result["ai_assessment"] = measure(turns, probes, study, ai["assessments"])
        result["ai_assessment"]["failed"].extend(failures)
    return result


if __name__ == "__main__":
    data = load()
    report = audit(data, json.loads((RESULTS.parent / "SK069N-AI-review.json").read_bytes()))
    form = sk069i.render(data, phase="SK-06.9N", download="sk069n-grades.json")
    (RESULTS.parent / "SK069N-review.html").write_bytes(form.encode())
    (RESULTS.parent / "SK069N-audit.json").write_bytes((json.dumps(report, indent=2) + "\n").encode())
    print(json.dumps(report["ai_assessment"], indent=2))
