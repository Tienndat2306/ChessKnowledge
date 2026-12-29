"""Export measured metrics and blank grading forms. Keep synthetic replies outside Git."""
import argparse
import hashlib
import json
from pathlib import Path


def export(folder, output):
    output.mkdir(parents=True, exist_ok=False)
    bundle, grades = {}, {}
    for arm in ("off", "lexical", "hybrid"):
        meta = json.loads((folder/f"{arm}.json").read_text("utf8"))
        turns = []
        grades[arm] = {}
        for line in (folder/f"{arm}.jsonl").read_text("utf8").splitlines():
            row = json.loads(line)
            if hashlib.sha256(row.pop("answer").encode()).hexdigest() != row["hash"]:
                raise ValueError("Answer digest mismatch")
            grades[arm][row["id"]] = dict(hash=row["hash"], supported=None, address_ok=None,
                                          critical=None, reason="")
            turns.append(row)
        bundle[arm] = meta | {"turns": turns}
    for name, data in (("measurements",bundle), ("grades",grades)):
        (output/f"{name}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False)+"\n", encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.folder, args.output)
