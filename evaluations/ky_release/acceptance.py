"""Validate frozen SK-06.9F turns and score only independently reviewed answers."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import chess

from .heldout import ROOT, digest, unique_fields, validate_rows
from .score import cases_for, check, mark, measure, rows

MANIFEST = Path(__file__).with_name("sk069f.json")
RESULTS = ROOT / "evaluations/results/ky_sk069f"
STUDY = json.loads(MANIFEST.read_bytes())
RUNS = {
    "lexical": "486ba33a14e131fc7336aeee49915d2ea588bc4009068e6a6eba1b6ae236014a",
    "hybrid": "1a2bf711f69638625c97133afcfc57882f8084fbd0d23629f2acc99c4ac6c356",
    "off": "9b921aecd0d710ef24648a0e1f27569c1cab8f249338eaf652ade9b42f0bd17a",
}


def load_arm(arm, folder=RESULTS):
    fingerprint = digest(MANIFEST)
    check(fingerprint == "afa23247108afd9ea46bcaf57f1ab4fc312329095f3ae6df9428363cce9888a7",
          "Changed acceptance study")
    check(arm in RUNS, "Unknown arm")
    suffixes = [""] if arm == "off" else ["", "-direct"]
    files = [folder / (arm + suffix + ".jsonl") for suffix in suffixes]
    run = sha256((fingerprint + "".join(map(digest, files))).encode()).hexdigest()
    check(run == RUNS[arm], "Changed turns or probes")
    turns = rows(folder, arm, study=STUDY, digest=fingerprint)
    probes = rows(folder, arm, "-direct", study=STUDY, digest=fingerprint) if arm != "off" else []
    validate_rows(STUDY, turns, probes, "SK069E")
    return turns, probes, run


def verify_example(example):
    board = chess.Board(example["fen"])
    check(board.is_valid() and example["moves"], "Invalid position or empty line")
    for uci, san in zip(example["moves"], example["san"], strict=True):
        move = board.parse_uci(uci)
        check(move and board.san(move) == san, "Mismatched SAN")
        board.push(move)


def review_cases():
    turns, _, _ = load_arm(STUDY["candidate"])
    source = RESULTS / "examples.json"
    check(digest(source) == "0c6bdbe62b4d41ec30e8dfa23f45d0017fefacd83703bb36aece12376a2208d4",
          "Changed evidence")
    examples = json.loads(source.read_bytes())
    check(set(examples) == {r[1] for r in STUDY["pairs"] if r[1]}, "Incomplete evidence")
    for example in examples.values():
        verify_example(example)
    cards = []
    for turn in turns:
        key, target, address, en, vi, rubric = STUDY["pairs"][len(cards) // 2]
        lang = turn["language"]
        check(turn["id"] == key + "-" + lang, "Unexpected question")
        cards.append(dict(id=turn["id"], question=en if lang == "en" else vi,
                          lang=lang, who="you" if lang == "en" else address, target=target,
                          rubric=rubric, reply=turn["reply"], refs=turn["refs"],
                          sha256=sha256(turn["reply"].encode()).hexdigest(), example=examples.get(target)))
    return cards


def breakdown(turns, study):
    """Separate irrelevant retrieved candidates from citations shown to a learner."""
    cases = cases_for(study)
    groups = {}
    for key in ("en", "vi", "guest", "signed"):
        subset = [t for t in turns if key in (t["language"], t["path"])]
        positives = [t for t in subset if cases[t["id"]][0]]
        gaps = [t for t in subset if not cases[t["id"]][0]]
        groups[key] = dict(
            answerable=len(positives), gaps=len(gaps),
            answers_with_target_citation=sum(mark(t, None, cases)["cited"] for t in positives),
            fallback_on_answerable=sum(t["source"] != "ollama" for t in positives),
            gaps_with_hits=sum(bool(t.get("hits")) for t in gaps),
            gaps_with_references=sum(bool(t["refs"]) for t in gaps),
        )
    return groups


def audit(arm, packet=None):
    candidate = STUDY["candidate"]
    check(packet is None or arm == candidate, "Grades only apply to the preselected arm")
    turns, probes, run = load_arm(arm)
    if arm == candidate:
        review_cases()
    grades = None
    if packet is not None:
        check(isinstance(packet, dict) and set(packet) == {"run", "reviewer", "independent", candidate}
              and packet["run"] == run, "Wrong review packet")
        check(packet["independent"] is True and isinstance(packet["reviewer"], str)
              and 1 <= len(packet["reviewer"].strip()) <= 80, "Independent reviewer required")
        grades = packet[candidate]
        fields = {"label", "sha256", "language", "address", "critical"}
        check(isinstance(grades, dict) and all(isinstance(g, dict) and fields <= g.keys()
              and isinstance(g["label"], str) for g in grades.values()), "Invalid grade fields")
    stats = measure(turns, probes, STUDY, grades)
    if grades is not None:
        cases = cases_for(STUDY)
        stats["failed_turns"] = [t["id"] for t in turns if not mark(t, grades[t["id"]], cases)["pass_turn"]]
    reviewed = grades is not None
    review = ("graded" if reviewed else "pending") if arm == candidate else "diagnostic"
    decision = "requires_release_decision" if reviewed and not stats["failed"] else "keep_disabled"
    return dict(arm=arm, run=run, release=STUDY["release"], review=review, decision=decision,
                breakdown=breakdown(turns, STUDY), **stats)


def read_review(path):
    packet = json.loads(path.read_bytes(), object_pairs_hook=unique_fields)
    check(isinstance(packet, dict), "Expected a review object")
    return packet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grades", type=Path, help="Independent review exported from SK069F-review.html")
    args = parser.parse_args()
    try:
        packet = read_review(args.grades) if args.grades else None
        results = {arm: audit(arm, packet if arm == STUDY["candidate"] else None) for arm in STUDY["arms"]}
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
