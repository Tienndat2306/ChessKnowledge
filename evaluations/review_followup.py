"""Create an offline, arm-masked review form and verify returned scores locally."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import tempfile

from senseiknowledge.ingest import parse
from senseiknowledge.validation import replay
from .followup import ROOT, STUDY, build, read
from .score_followup import score, validate_pins


def references():
    result = {}
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        build(folder)
        for name in read(folder / "manifest.json")["files"]:
            lesson = parse((folder / name).read_bytes(), name)
            key = lesson.document_id + ".r1.c01"
            text = lesson.title + " — " + lesson.text
            if lesson.example:
                line = replay(lesson.example)
                text += "\n" + lesson.example.start_fen + "\n" + " ".join(line["moves_san"])
            result[key] = text
    return result


def prepare(folder):
    from .run import save

    cases = {c["id"]: c for c in read(STUDY / "questions.json") if c["ky"]}
    key, cards = {}, []
    bundle = read(folder / "review/measurements.json")
    pins = bundle["off"]["pins"]
    validate_pins(pins)
    for group in ("seed", "foundations"):
        for path in (ROOT / "fixtures" / group).glob("*.json"):
            digest = hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            if pins.get(path.relative_to(ROOT).as_posix()) != digest:
                raise ValueError("Review reference changed")
    refs = references()
    for arm in read(STUDY / "protocol.json")["arms"]:
        if bundle[arm]["pins"] != pins:
            raise ValueError("Mismatched study inputs")
        path = folder / (arm + ".jsonl")
        raw = [json.loads(line) for line in path.read_text("utf8").splitlines()]
        if len(raw) != len(cases) or {r["id"] for r in raw} != cases.keys():
            raise ValueError("Incomplete answers")
        for row, meta in zip(raw, bundle[arm]["turns"], strict=True):
            answer = row.pop("answer")
            if meta != row or hashlib.sha256(answer.encode()).hexdigest() != row["hash"]:
                raise ValueError("Answer does not match the measurements")
            case = cases[row["id"]]
            ticket = secrets.token_hex(12)
            key[ticket] = [arm, row["id"], row["hash"]]
            reference = (refs[f"{case['expected']}.{case['language']}.r1.c01"] if case["expected"]
                         else "Coverage gap. No supporting lesson.")
            cards.append(dict(ticket=ticket, question=case["question"], answer=answer,
                              expected=case["language"].upper() + " · " + case["address"],
                              rubric=case["rubric"], reference=reference,
                              citation="\n".join(refs[k] for k in row["citations"]) or "None"))
    secrets.SystemRandom().shuffle(cards)
    template = Path(__file__).with_name("review_form.html").read_text("utf8")
    payload = json.dumps(cards, ensure_ascii=False).replace("<", "\\u003c")
    destination = folder / "independent"
    destination.mkdir(exist_ok=False)
    save(destination / "private-key.json", key)
    (destination / "review.html").write_text(template.replace("/*CARDS*/", payload), encoding="utf8")


def unmask(bundle, key, responses):
    if responses.keys() != key.keys():
        raise ValueError("Incomplete or unrelated review")
    grades = {name: {} for name in bundle}
    for ticket, (arm, case, digest) in key.items():
        if case in grades[arm]:
            raise ValueError("Duplicate case")
        review = responses[ticket]
        if set(review) != {"supported", "address_ok", "critical", "reason"}:
            raise ValueError("Unexpected review fields")
        grades[arm][case] = dict(review, hash=digest)
    return grades, score(bundle, grades)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--completed", type=Path)
    args = parser.parse_args()
    if args.completed:
        destination = args.folder / "independent"
        grades, summary = unmask(read(args.folder / "review/measurements.json"),
                                 read(destination / "private-key.json"), read(args.completed))
        with (destination / "reviewed.json").open("x", encoding="utf8") as out:
            json.dump(dict(grades=grades, summary=summary), out, ensure_ascii=False, indent=2)
    else:
        prepare(args.folder)
