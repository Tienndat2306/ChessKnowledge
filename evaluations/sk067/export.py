"""Export question-level rankings for the reviewer. No raw responses or lesson content."""
import csv
import io
import json
from .run import ROOT, cases

RESULTS = ROOT.parent / "results/sk067"


def lesson(key):
    if key.startswith("lichess.puzzle."):
        return bytes.fromhex(key.split(".")[-1]).decode()
    return key


def render(data):
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["Split", "Language", "Question", "Expected", "Active top 1", "SK-06.6 top 1",
                     "Trial top 1", "Trial top 2", "Trial top 3", "Trial preview", "Cited chunk"])
    for q in cases():
        key = q["id"]
        row = data["trial"]["rows"][key]
        before = data["baseline"].get(key, ["N/A"])
        active = data["active"]["rows"][key]["ids"]
        writer.writerow([q["split"], q["lang"], q["query"], lesson(q["target"] or ""),
                         lesson(active[0]) if active else "", lesson(before[0]) if before else "",
                         *[lesson(i) for i in (row["ids"] + [""] * 3)[:3]],
                         row["preview"], row["citation"]])
    return output.getvalue()


if __name__ == "__main__":
    report = json.loads((RESULTS / "report.json").read_text("utf8"))
    (RESULTS / "questions.csv").write_text(render(report), encoding="utf-8-sig", newline="")
