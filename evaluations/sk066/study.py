"""Inputs shared by live measurements and the offline scorecard."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
POLICY = json.loads((ROOT / "protocol.json").read_text("utf8"))
ARMS = ("off", "lexical", "hybrid")


def digest(value):
    return hashlib.sha256(value).hexdigest()


def inputs():
    return {name: digest((ROOT / name).read_text("utf8").encode())
            for name in ("protocol.json", "questions.json")}


def questions():
    rows = json.loads((ROOT / "questions.json").read_text("utf8"))
    for row in rows:
        target = row["target"]
        if target and not target.startswith("chess."):
            target = "lichess.puzzle." + target.encode().hex()
        for lang in ("en", "vi"):
            yield dict(id=row["family"] + "-" + lang, target=target,
                       lang=lang, split=row["split"], query=row[lang],
                       address="you" if lang == "en" else row["address"],
                       rubric=row["rubric"], answer=row["answer"])


def calibrate(dev):
    if not dev or any(q["split"] != "dev" for q, _ in dev):
        raise ValueError("dev only")
    scores = []
    for cutoff in POLICY["thresholds"]:
        top = recall = false = 0
        for q, ranked in dev:
            ids = [key for key, score in ranked if score >= cutoff]
            if q["target"]:
                recall += q["target"] in ids
                top += q["target"] in ids[:1]
            else:
                false += bool(ids)
        scores.append(dict(cutoff=cutoff, recall=recall, top=top, false=false))
    best = max((s["recall"], s["top"], s["cutoff"]) for s in scores if not s["false"])
    return dict(cutoff=best[-1], scores=scores)
