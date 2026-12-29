"""Validate one standard chess line. Do not infer forced mate from a replay."""
import re

import chess

from senseiknowledge.contracts import Example


def replay(example: Example) -> dict:
    board = chess.Board(example.start_fen)
    if not board.is_valid() or not example.moves_uci:
        raise ValueError("invalid_board_or_empty_line")
    san = []
    for uci in example.moves_uci:
        move = chess.Move.from_uci(uci)
        if board.is_game_over() or move not in board.legal_moves:
            raise ValueError("illegal_move")
        san.append(board.san(move))
        board.push(move)
    claims = {
        "checkmate": board.is_checkmate(),
        "check": board.is_check() and not board.is_checkmate(),
        "stalemate": board.is_stalemate(),
        "legal": True,
    }
    if not claims.get(example.claim):
        raise ValueError("unverified_claim")
    return dict(moves_san=san, final_fen=board.fen(),
                side_to_move="white" if board.turn else "black", validator=chess.__version__)


def parse_pgn(value: str, claim: str) -> Example:
    """Strict single mainline PGN subset. Reject unparsed text and side lines."""
    tags = {}
    lines = value.strip().splitlines()
    while lines and lines[0].startswith("["):
        match = re.fullmatch(r'\[(\w+)\s+"([^"]*)"\]', lines.pop(0).strip())
        if not match or match[1] in tags:
            raise ValueError("invalid_header")
        tags[match[1]] = match[2]
    if tags.get("Variant", "Standard").lower() != "standard":
        raise ValueError("unsupported_variant")
    if tags.get("SetUp", "0") != ("1" if "FEN" in tags else "0"):
        raise ValueError("invalid_setup")
    start = tags.get("FEN", chess.STARTING_FEN)
    board = chess.Board(start)
    tokens = re.sub(r"\d+\.(?:\.\.)?", " ", " ".join(lines)).split()
    if not tokens or tokens[-1] not in ("1-0", "0-1", "1/2-1/2", "*"):
        raise ValueError("missing_result")
    result = tokens.pop()
    if len(tokens) > 40:
        raise ValueError("line_too_long")
    moves = []
    for token in tokens:
        move = board.parse_san(token)
        if move not in board.legal_moves or token != board.san(move):
            raise ValueError("invalid_san")
        moves.append(move.uci())
        board.push(move)
    if result != board.result() or tags.get("Result", result) != result:
        raise ValueError("unverified_result")
    example = Example(variant="standard", start_fen=start, moves_uci=moves, claim=claim)
    replay(example)
    return example
