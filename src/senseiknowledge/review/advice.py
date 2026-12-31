"""Read-only, revision-specific evidence for bilingual reviewers."""
from functools import lru_cache
import json
from pathlib import Path
import re

from sqlalchemy import text

from senseiknowledge.puzzle_engine import facts
from . import publication


@lru_cache(maxsize=1)
def notes():
    path = Path(__file__).resolve().parents[3] / "fixtures/coaching/review_notes.json"
    return json.loads(path.read_text("utf8"))


def annotated_digests():
    return [digest for note in notes().values() for digest in note["digests"]]


def squares(body):
    return set(re.findall(r"[a-h][1-8]", body))


def assess_evidence(q, pair, evidence):
    """Called only for a technically verified pair. No human decisions are inferred."""
    en, vi = pair
    left, right = en["payload"]["text"], vi["payload"]["text"]
    board = facts(en["payload"]["example"])
    flags = []
    delta = sorted(squares(left) ^ squares(right))
    if delta:
        flags.append("squareMismatch")
    if not re.search(r"[a-z]{3}", left.lower()) or not re.search(r"[À-ỹ]", right):
        flags.append("languageCheck")
    if len(board["mates"]) > 1:
        flags.append("severalMates")
    if any(san not in body for body in (left, right) for san in board["mates"]) and len(board["mates"]) > 1:
        flags.append("missingMate")
    ranks, engine = None, None
    if q["en_revision"] != q["base_revision"] or q["vi_revision"] != q["base_revision"]:
        flags.append("newVersion")
    elif evidence:
        signals = q["signals"]
        if signals.get("en_vi_rank") and signals.get("vi_en_rank"):
            ranks = [signals["en_vi_rank"], signals["vi_en_rank"]]
            if max(ranks) > 1:
                flags.append("translationRank")
        stored = evidence.get("analysis", [])
        if (evidence.get("facts") != json.loads(json.dumps(board))
                or len(stored) != len(board["events"])
                or any(not a.get("candidates") or a.get("ply") != i * 2 + 1 or
                       a.get("played", {}).get("move") != en["moves_uci"][2*i]
                       for i, a in enumerate(stored))):
            flags.append("engineMismatch")
        else:
            engine = dict(name=evidence["engine"], moves=len(stored),
                          differences=sum(a["played"]["move"] != a["candidates"][0]["move"]
                                          for a in stored))
            if engine["differences"]:
                flags.append("engineChoice")
    elif q["signals"].get("puzzle"):
        flags.append("engineMismatch")
    if q["priority"] and not flags:
        flags.append("priorityHistory")
    note = notes().get(q["concept_id"])
    comment = None
    if note and note["digests"] == [r["normalized_digest"] for r in pair]:
        comment = {lang: note[lang] for lang in ("en", "vi")}
    attention = bool({"missingMate", "squareMismatch", "engineMismatch", "languageCheck"} & set(flags))
    return dict(level="check" if attention else "watch" if flags else "standard",
                flags=flags, line=board["line"], replies=board["events"][0]["replies"],
                mates=board["mates"], squares=delta, ranks=ranks, engine=engine, note=comment)


def screen(conn, q):
    """Resolve only the latest editions with current display permission."""
    if not {q["en_status"], q["vi_status"]} <= {"validated", "approved", "published"}:
        return None
    try:
        pair = publication.check_pair(conn, q["concept_id"])
    except ValueError:
        return dict(level="blocked", flags=["invalidPair"], note=None)
    if any(r["revision"] != q[r["language"] + "_revision"] or r["source_id"] != q["source_id"]
           for r in pair):
        return None
    evidence = conn.scalar(text("""
        SELECT evidence FROM puzzle_evidence
        WHERE concept_id=:concept_id AND en_doc=:en_doc AND vi_doc=:vi_doc
    """), q)
    return assess_evidence(q, pair, evidence)
