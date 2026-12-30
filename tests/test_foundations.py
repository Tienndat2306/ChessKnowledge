"""Exercise the chess claims of the bilingual drafts beyond mere move legality."""
import json
import unicodedata

import chess
import pytest

from conftest import ROOT
from senseiknowledge.indexing import chunks
from senseiknowledge.ingest import Manifest, parse
from senseiknowledge.validation import replay

FOLDER = ROOT / "fixtures/foundations"
MANIFEST = Manifest.model_validate_json((FOLDER / "manifest.json").read_bytes())
COVERAGE = {
    "scholar-defense": ["defense"],
    "pawn-definition": ["definition", "explanation"],
    "pawn-example": ["example"],
    "pawn-defense": ["defense"],
    "pawn-support": ["strategy"],
}


def lesson(key, language="en"):
    name = f"{key}.{language}.json"
    return parse((FOLDER / name).read_bytes(), name)


def positions(key):
    example = lesson(key).example
    board = chess.Board(example.start_fen)
    result = [board.copy()]
    for move in example.moves_uci:
        board.push_uci(move)
        result.append(board.copy())
    return result


def test_foundations_manifest():
    expected = {f"{key}.{lang}.json" for key in COVERAGE for lang in ("en", "vi")}
    assert len(MANIFEST.files) == len(expected)
    assert set(MANIFEST.files) == expected
    assert {file.name for file in FOLDER.iterdir()} == expected | {"manifest.json"}
    assert MANIFEST.locator == FOLDER.relative_to(ROOT).as_posix()


@pytest.mark.parametrize("key", COVERAGE)
def test_foundations_pair(key):
    en, vi = lesson(key), lesson(key, "vi")
    assert en.language == "en" and vi.language == "vi"
    assert en.title != vi.title and en.text != vi.text
    assert en.concept_id == vi.concept_id and en.topic == vi.topic
    assert en.intents == vi.intents == COVERAGE[key]
    assert en.example == vi.example and en.example.claim == "legal"
    for item in (en, vi):
        assert item.domain == "chess" and item.status == "draft"
        assert item.source_id == MANIFEST.source_id
        assert item.revision == 1 and item.difficulty == "beginner"
        assert unicodedata.is_normalized("NFC", item.text)
        chunk, = chunks(item)
        assert chunk["body"] == item.text
        assert len(json.dumps({chunk["chunk_id"]: item.text}, ensure_ascii=False).encode()) <= 1450
        assert replay(item.example)["moves_san"]


def immediate_mates(board):
    mates = []
    for move in list(board.legal_moves):
        board.push(move)
        if board.is_checkmate():
            mates.append(move.uci())
        board.pop()
    return mates


def test_defense_intercepts_both_queen_attacks():
    line = positions("scholar-defense")
    attack = parse((ROOT / "fixtures/seed/en.json").read_bytes(), "en.json").example
    assert attack.moves_uci[:5] == lesson("scholar-defense").example.moves_uci[:5]
    threat, block, renewal, defended = line[5:]
    assert not threat.is_check() and threat.turn == chess.BLACK
    assert set(threat.attackers(chess.WHITE, chess.F7)) == {chess.C4, chess.H5}
    mistake = threat.copy()
    mistake.push_uci(attack.moves_uci[5])
    assert attack.moves_uci[6] in immediate_mates(mistake)
    assert set(block.attackers(chess.WHITE, chess.F7)) == {chess.C4}
    assert chess.H5 in block.attacks(chess.G6)
    assert not immediate_mates(block)
    assert set(renewal.attackers(chess.WHITE, chess.F7)) == {chess.C4, chess.F3}
    assert defended.piece_at(chess.F6) == chess.Piece(chess.KNIGHT, chess.BLACK)
    assert set(defended.attackers(chess.WHITE, chess.F7)) == {chess.C4}
    assert not defended.is_game_over() and not immediate_mates(defended)


def white_pawn_passed(board, square):
    assert board.piece_at(square) == chess.Piece(chess.PAWN, chess.WHITE)
    return not any(abs(chess.square_file(other) - chess.square_file(square)) <= 1
                   and chess.square_rank(other) > chess.square_rank(square)
                   for other in board.pieces(chess.PAWN, chess.BLACK))


def test_pawn_status_depends_on_enemy_pawns():
    start, advanced = positions("pawn-definition")
    assert white_pawn_passed(start, chess.D4) and white_pawn_passed(advanced, chess.D5)
    start, choice, final = positions("pawn-example")
    assert not white_pawn_passed(start, chess.D4)
    assert not white_pawn_passed(choice, chess.D5)
    assert chess.Move.from_uci("c6d5") in choice.legal_moves
    assert white_pawn_passed(final, chess.D5)


def test_king_blocks_pawn_without_claiming_a_draw():
    start, final = positions("pawn-defense")
    assert start.turn == chess.BLACK and white_pawn_passed(start, chess.D5)
    assert set(start.attacks(chess.D5)) == {chess.C6, chess.E6}
    assert not start.is_attacked_by(chess.WHITE, chess.D6)
    assert final.king(chess.BLACK) == chess.D6
    assert final.turn == chess.WHITE and not final.is_game_over()
    assert not any(move.from_square == chess.D5 for move in final.legal_moves)


def test_king_escorts_pawn():
    start, supported, reply, final = positions("pawn-support")
    assert white_pawn_passed(start, chess.D5)
    assert chess.Move.from_uci("d5d6") in start.legal_moves
    assert chess.D6 not in start.attacks(start.king(chess.WHITE))
    for board in (supported, reply):
        assert {chess.D5, chess.D6} <= set(board.attacks(board.king(chess.WHITE)))
    assert white_pawn_passed(final, chess.D6)
    assert chess.D6 in final.attacks(final.king(chess.WHITE))
