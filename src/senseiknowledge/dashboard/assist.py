"""Local reviewer suggestions only. No writes to lessons, releases or the retrieval index."""
from functools import lru_cache
import os
from pathlib import Path
import re
import shutil
from threading import Lock
from typing import Literal

import chess
import chess.engine
from fastapi import HTTPException
from pydantic import Field
from sqlalchemy import text

from senseiknowledge.contracts import Contract, Example
from senseiknowledge.encoder import Encoder, ROOT, REVISION
from senseiknowledge.ingest import ID
from senseiknowledge.validation import replay
from . import library

MODELS = Path(os.getenv("SK_MODEL_ROOT", ROOT))
worker = Lock()
GLOSSARY = {
    "king": "vua", "queen": "hậu", "rook": "xe", "knight": "mã", "bishop": "tượng",
    "pawn": "tốt", "passed pawn": "tốt thông", "open file": "cột mở", "square": "ô",
    "castling": "nhập thành", "skewer": "đòn xiên", "fork": "đòn đôi", "pin": "đòn ghim",
    "checkmate": "chiếu hết", "endgame": "tàn cuộc", "opening": "khai cuộc",
    "one square": "một ô", "enemy pawn": "tốt đối phương", "file": "cột",
    "rank": "hàng ngang", "castling rights": "quyền nhập thành", "chess": "cờ vua",
    "king safety": "an toàn của vua", "rook endgame": "tàn cuộc xe",
}


def protect_terms(value, terms):
    """Preserve domain terms and move notation across general-purpose translation."""
    substitutions = {}
    phrases = "|".join(re.escape(k) for k in sorted(terms, key=len, reverse=True))
    pattern = r"\b(?:" + phrases + r"|[a-h][1-8](?:[a-h][1-8][qrbn]?)?)\b"

    def reserve(match):
        key = str(9001 + len(substitutions))
        substitutions[key] = terms.get(match[0].lower(), match[0])
        return key

    if re.search(r"\d{4}", value):
        return value, {}
    return re.sub(pattern, reserve, value, flags=re.I), substitutions


def restore_terms(value, terms):
    for key, word in terms.items():
        if value.count(key) != 1:
            raise HTTPException(422, "translation_terms")
        value = value.replace("chiếc "+key, key).replace(key, word)
    return value[:1].upper()+value[1:]


class Request(Contract):
    document_id: ID
    revision: int = Field(ge=1, le=2147483647)
    action: Literal["machine_translation", "similarity", "engine"]
    consent: bool = False


@lru_cache(maxsize=2)
def translator(language):
    import ctranslate2
    import sentencepiece

    pair = "en_vi" if language == "en" else "vi_en"
    root = MODELS / f"translate-{pair}-1_9"
    return (sentencepiece.SentencePieceProcessor(model_file=str(root / "sentencepiece.model")),
            ctranslate2.Translator(str(root / "model"), device="cpu", intra_threads=2))


def translate(language, title, body):
    if len(body) > 6000:
        raise HTTPException(422, "translation_limit")
    tokenizer, model = translator(language)

    def sentences(value):
        if len(value.splitlines()) > 100:
            raise HTTPException(422, "translation_limit")
        result = []
        count = 0
        for paragraph in value.splitlines():
            segments = []
            for piece in re.split(r"(?<=[.!?])\s+", paragraph.strip()):
                if not piece:
                    continue
                masked, substitutions = protect_terms(piece, terms)
                tokens = tokenizer.encode(masked, out_type=str)
                count += 1
                if len(tokens) > 400 or count > 100:
                    raise HTTPException(422, "translation_limit")
                hypothesis = model.translate_batch([tokens], beam_size=3, max_input_length=400,
                                                   max_decoding_length=512)[0].hypotheses[0]
                if len(hypothesis) >= 512:
                    raise HTTPException(422, "translation_limit")
                # The shared CTranslate2 vocabulary contains target pieces absent from the
                # source tokenizer. Join the SentencePiece boundaries directly.
                output = "".join(hypothesis).replace("▁", " ").strip()
                segments.append(restore_terms(output, substitutions))
            result.append(" ".join(segments))
        return "\n".join(result)

    terms = GLOSSARY if language == "en" else {v:k for k,v in GLOSSARY.items()}
    heading = terms.get(re.sub("^the ", "", title.lower()))
    return dict(title=heading.capitalize() if heading else sentences(title),
                text=sentences(body), model="Argos 1.9")


def analyze(example):
    example = Example.model_validate(example)
    replay(example)
    board = chess.Board(example.start_fen)
    move = chess.Move.from_uci(example.moves_uci[0])
    path = shutil.which("stockfish") or "/usr/games/stockfish"
    with chess.engine.SimpleEngine.popen_uci(path, timeout=8) as engine:
        engine.configure({"Threads": 1, "Hash": 16})
        limit = chess.engine.Limit(nodes=30000, time=1)
        best = engine.analyse(board, limit)
        played = engine.analyse(board, limit, root_moves=[move])
        return dict(model=engine.id["name"], best=board.san(best["pv"][0]),
                    played=board.san(move), best_score=str(best["score"].white()),
                    played_score=str(played["score"].white()), depth=best["depth"],
                    variation=board.variation_san(best["pv"][:8]))


@lru_cache(maxsize=1)
def encoder():
    return Encoder(model_root=MODELS)


def conflicts(a, b):
    left, right = a.get("example"), b.get("example")
    if left and right and (left["start_fen"], left["moves_uci"]) == (right["start_fen"], right["moves_uci"]):
        if left["claim"] != right["claim"] and "legal" not in (left["claim"], right["claim"]):
            return True
    negative = r"\b(?:not|never|cannot|can't|không|chẳng|cấm)\b"
    return bool(re.search(negative, a["text"].lower())) != bool(re.search(negative, b["text"].lower()))


def compare(item, candidates):
    model = encoder()

    def vector(p):
        return model.encode(p["title"]+" "+p["text"])

    v = vector(item["payload"])
    matches = []
    for row in candidates:
        similarity = sum(x*y for x, y in zip(v, vector(row["payload"])))
        if similarity >= 0.89:
            matches.append(dict(document_id=row["document_id"], revision=row["revision"],
                                title=row["title"], score=round(similarity, 4),
                                conflict=conflicts(item["payload"], row["payload"])))
    hits = sorted(matches, key=lambda m: (m["conflict"], m["score"]), reverse=True)
    return dict(model="E5 "+REVISION[:8], checked=len(candidates), matches=hits[:5])


def candidates(conn, item):
    return library.rows(conn, """
        SELECT DISTINCT ON (d.document_id) d.document_id,r.revision,r.title,r.payload
        FROM revisions r JOIN documents d USING(document_id)
        JOIN eligible_sources s USING(source_id)
        WHERE d.language=:language AND d.domain=:domain AND d.topic=:topic AND d.document_id<>:doc
          AND r.status IN ('validated','approved','published') AND r.payload IS NOT NULL
          AND s.permitted_uses @> '{"embedding": true}'
        ORDER BY d.document_id, r.revision DESC LIMIT 40
    """, language=item["language"], domain=item["domain"], topic=item["topic"], doc=item["document_id"])


def run(engine, data, actor):
    from .scheduler import event

    if not worker.acquire(blocking=False):
        raise HTTPException(429, "assist_busy")
    try:
        with engine.connect() as conn:
            item = library.detail(conn, data.document_id, data.revision)
            if not item["payload"] or not item["eligible"] or item["status"] == "withdrawn":
                raise ValueError("unavailable")
            peers = []
            if data.action == "similarity":
                if not item["embedding"]:
                    raise HTTPException(403, "embedding_required")
                peers = candidates(conn, item)
        if data.action == "machine_translation":
            if not data.consent or any(v["language"] != item["language"] for v in item["versions"]):
                raise HTTPException(409, "translation_permission")
            result = translate(item["language"], item["title"], item["payload"]["text"])
        elif data.action == "engine":
            if item["domain"] != "chess" or not item["moves_san"]:
                raise ValueError("unavailable")
            result = analyze(item["payload"]["example"])
        else:
            result = compare(item, peers)
        # Recheck after inference, without holding a database transaction during model work.
        with engine.begin() as conn:
            fresh = library.detail(conn, data.document_id, data.revision)
            if not fresh["payload"] or not fresh["eligible"] or fresh["status"] == "withdrawn":
                raise ValueError("unavailable")
            if data.action == "similarity" and (not fresh["embedding"] or candidates(conn, fresh) != peers):
                raise ValueError("unavailable")
            event(conn, actor, data.action, f"{data.document_id}.r{data.revision}", result["model"])
        return result
    except (OSError, ImportError, RuntimeError, TimeoutError, chess.engine.EngineError):
        raise HTTPException(503, "assist_missing") from None
    finally:
        worker.release()
