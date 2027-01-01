"""Check the deployed language adjustment against every archived conversation turn."""
import json
import subprocess

from verify_sk069g import ROOT, check_private, inspect


def resolve_snapshot(image, payload):
    program = """
import json, sys
from app.coach.context import resolve, Thread

bank, rows = json.load(sys.stdin)
prompts = {family + "-" + lang: prompt for family, _, _, en, vi, _ in bank["pairs"]
           for lang, prompt in (("en", en), ("vi", vi))}
seen = {}
for row in rows:
    key = row["id"]
    prior = seen.get(row["previous"], Thread())
    seen[key] = resolve(prior, prompts[key], row["ui"])
print(json.dumps({k: [v.language, v.learner] for k, v in seen.items()}))
"""
    return json.loads(subprocess.check_output(
        ["docker", "run", "--rm", "-i", "--pull=never", "--network=none", "-e", "PYTHONPATH=/app/backend",
         image, "python", "-c", program], input=payload, timeout=45))


def main():
    check_private()
    folder = ROOT / "evaluations/results/SK069J-regression"
    bank = json.loads((folder / "study.json").read_bytes())
    pilot = json.loads((ROOT / "docs/SK069J-pilot.json").read_bytes())
    assert inspect("backend")["Image"] == pilot["backend"]
    assert inspect("knowledge-api")["Image"] == bank["knowledge"] == pilot["knowledge"]
    assert bank["release"] == pilot["release"]
    rows = [json.loads(line) for line in (folder / "lexical.jsonl").read_text("utf8").splitlines()]
    payload = json.dumps([bank, rows]).encode()
    # The measured version inherited the resolver from SK-06.9H unchanged.
    baseline = json.loads((ROOT / "docs/SK069H-snapshot.json").read_bytes())
    before = resolve_snapshot(baseline["backend"], payload)
    after = resolve_snapshot(pilot["backend"], payload)
    assert len(before) == len(rows) == 60 and before == after
    assert all(after[row["id"]][0] == row["language"] for row in rows)
    print("Trial isolation and image checks passed. Language and address match on all 60 saved inputs.")


if __name__ == "__main__":
    main()
