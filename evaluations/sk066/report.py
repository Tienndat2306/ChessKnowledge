"""Build the self-contained bilingual retrieval comparison, without answer text."""
import argparse
import json
from pathlib import Path

from .score import ARCHIVE, rank, read, score
from .study import ROOT, questions


def label(key):
    if key and key.startswith("lichess.puzzle."):
        return bytes.fromhex(key.split(".")[-1]).decode()
    return key.removeprefix("chess.") if key else ""


def render(folder=ARCHIVE):
    data, grades = read(folder)
    summary = score(data, grades)
    rows = []
    for q in questions():
        item = dict(lang=q["lang"], split=q["split"], query=q["query"], target=label(q["target"]))
        for arm, result in data["rows"][q["id"]].items():
            if arm == "off":
                continue
            grade = grades.get(q["id"] + "/" + arm)
            item[arm] = dict(hits=list(map(label, result["ids"])), rank=rank(q, result),
                             risk=bool(grade and grade["critical"]))
        rows.append(item)
    payload = json.dumps(dict(rows=rows, failed=any(summary[a]["failed"] for a in
                                                    ("lexical", "hybrid"))), ensure_ascii=False)
    return (ROOT / "report.html").read_text("utf8").replace("__DATA__", payload.replace("<", "\\u003c"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=ARCHIVE)
    folder = parser.parse_args().folder
    (folder / "index.html").write_text(render(folder), "utf8")
