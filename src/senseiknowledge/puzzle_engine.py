"""Local, bounded analysis. Only replay-derived facts may enter a lesson."""
import csv
import json
import re
import shutil

import chess
import chess.engine
import httpx

from .collection.feeds import puzzle_pair
from .contracts import Example
from .validation import replay

MODEL = "qwen2.5:0.5b"
VALUES = (0, 1, 3, 3, 5, 9, 0)


def record(line, source):
    row = next(csv.reader([line], strict=True))
    if len(row) not in (9, 10, 11) or not re.fullmatch(
            r"https://lichess.org/(?:game/)?[a-zA-Z0-9]{8}(?:/black)?#\d+", row[8]):
        raise ValueError("invalid_metadata")
    moves = row[2].split()
    board = chess.Board(row[1])
    if len(moves) < 2 or not board.is_valid() or board.is_game_over() or moves[0] == "0000":
        raise ValueError("invalid_puzzle")
    setup = board.push_uci(moves[0])
    themes = row[7].split()
    if any(not re.fullmatch("[a-zA-Z0-9_-]{1,60}", tag) for tag in themes):
        raise ValueError("invalid_themes")
    pair = list(puzzle_pair(row[0], board.fen(), moves[1:], themes, source))
    rating, deviation, popularity, plays = map(int, row[3:7])
    if min(rating, deviation, plays) < 0 or abs(popularity) > 100:
        raise ValueError("invalid_rating")
    return pair, dict(id=row[0], original_fen=row[1], setup=setup.uci(), rating=rating,
                      deviation=deviation, popularity=popularity, plays=plays, themes=themes,
                      game=row[8], openings=row[9].split() if len(row)>9 else [],
                      daily=row[10] if len(row)>10 else "")


def material(board, color):
    return sum(VALUES[p.piece_type] * (1 if p.color == color else -1)
               for p in board.piece_map().values())


def pinned(board, color):
    return {s for s in chess.SquareSet(board.occupied_co[color]) if board.is_pinned(color, s)}


def facts(example):
    line = Example.model_validate(example)
    checked = replay(line)
    board = chess.Board(line.start_fen)
    us = board.turn
    initial = material(board, us)
    mates = []
    for move in board.legal_moves:
        if board.gives_check(move):
            board.push(move)
            mate = board.is_checkmate()
            board.pop()
            if mate:
                mates.append(board.san(move))
    result = dict(side="white" if us else "black", king=chess.square_name(board.king(not us)),
                  balance=initial, in_check=board.is_check(), legal=board.legal_moves.count(),
                  line=board.variation_san([chess.Move.from_uci(m) for m in line.moves_uci]),
                  san=checked["moves_san"], mates=sorted(mates), events=[])
    for i, uci in enumerate(line.moves_uci):
        move = board.parse_uci(uci)
        to = move.to_square
        captures = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(to)
        before = pinned(board, not us)
        board.push(move)
        if i % 2:
            continue
        # Geometric attacks alone do not prove a material win.
        targets = board.attacks(to) & board.occupied_co[not us] & ~board.pawns
        event = dict(ply=i+1, move=checked["moves_san"][i], square=chess.square_name(to),
                     piece=board.piece_type_at(to), captured=captures,
                     targets=[(chess.square_name(s), board.piece_type_at(s)) for s in targets],
                     pins=[chess.square_name(s) for s in sorted(pinned(board, not us)-before)],
                     replies=board.legal_moves.count(), check=board.is_check(),
                     double=len(board.checkers()) > 1, mate=board.is_checkmate(),
                     promotion=move.promotion)
        result["events"].append(event)
    return result | dict(delta=material(board, us)-initial, mate=board.is_checkmate(),
                         final=board.fen())


def engine():
    return chess.engine.SimpleEngine.popen_uci(shutil.which("stockfish") or "/usr/games/stockfish",
                                                timeout=25)


def analyze(sf, example, nodes=180000):
    board = chess.Board(example["start_fen"])
    results = []
    for i, uci in enumerate(example["moves_uci"]):
        move = board.parse_uci(uci)
        if i % 2 == 0:
            limit = chess.engine.Limit(nodes=nodes if not i else nodes//2)
            lines = sf.analyse(board, limit, multipv=2, game=object())
            def describe(info):
                pv = info["pv"][:6]
                return dict(move=pv[0].uci(), san=board.san(pv[0]), depth=info["depth"],
                            score=str(info["score"].pov(board.turn)), pv=board.variation_san(pv))
            played = next((item for item in lines if item["pv"][0] == move), None)
            if played is None:
                played = sf.analyse(board, limit, root_moves=[move])
            results.append(dict(ply=i+1, played=describe(played), candidates=list(map(describe, lines))))
        board.push(move)
    return dict(engine=sf.id["name"], nodes=nodes, analysis=results)


def choices(f):
    options = []
    for item in f["events"]:
        for key in ("mate", "promotion", "double", "pins", "captured", "check"):
            if item[key] and key not in options:
                options.append(key)
        if len(item["targets"]) >= 2 and "fork" not in options:
            options.append("fork")
    if not f["mate"]:
        options.append("replies")
        if f["delta"]:
            options.append("material")
    return options


def plan(f, use_model):
    options = choices(f)
    if not use_model:
        return next(x for x in ("mate", "promotion", "double", "fork", "pins", "check",
                                "captured", "replies") if x in options)
    # Constrain the output vocabulary. No model-authored claims, URLs or commands.
    schema = {"type":"object", "properties":{"focus":{"type":"string", "enum":options}},
              "required":["focus"], "additionalProperties":False}
    prompt = ("Choose one teaching focus for this chess exercise. Prefer a specific tactic "
              "over material or number of replies. Return JSON with focus from "
              + ", ".join(options) + ". Line " + f["line"] + ". Material change " + str(f["delta"]))
    with httpx.Client(trust_env=False, timeout=60) as client:
        data = client.post("http://127.0.0.1:11434/api/generate", json=dict(
            model=MODEL, prompt=prompt, format=schema, stream=False,
            options=dict(temperature=0, seed=64, num_predict=40, num_ctx=1024)
        )).raise_for_status().json()
    answer = json.loads(data["response"])
    if not isinstance(answer, dict) or set(answer) != {"focus"} or answer["focus"] not in options:
        raise ValueError("unverified_focus")
    return answer["focus"]
