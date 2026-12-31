"""Check the real Ky topic router on the cues used by the release verification."""
import csv
import json
from pathlib import Path
import subprocess

from verify_sk06_release import CUES

ROOT = Path(__file__).resolve().parents[1]
STUDY = json.loads((ROOT / "evaluations/ky_release/study.json").read_bytes())
PROGRAM = """
import json,sys
from app.coach.intent import topic
for row in json.load(sys.stdin):
    subject = topic(row["cue"], row["language"])
    row["lookup"] = subject.lookup_query(row["language"]) if subject else None
    print(json.dumps(row))
"""


def main():
    cases = []
    with (ROOT / "docs/SK06-release.csv").open(encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            if row["active_editions"] != "2":
                continue
            key = row["concept"]
            cues = ("Lichess " + row["puzzle"],) * 2 if row["puzzle"] else CUES[key]
            for lang, cue in zip(("en", "vi"), cues):
                cases.append(dict(concept=key, language=lang, cue=cue))
    if len(cases) != STUDY["editions"]:
        raise ValueError("Inventory drift")
    result = subprocess.check_output(["docker", "run", "--rm", "--pull=never", "--network",
        "none", "-i", "-e", "PYTHONPATH=/app/backend", STUDY["backend"], "python", "-c", PROGRAM],
        input=json.dumps(cases).encode(), timeout=60)
    if len(result.splitlines()) != len(cases):
        raise ValueError("Missing topic results")
    print(result.decode().strip())


if __name__ == "__main__":
    main()
