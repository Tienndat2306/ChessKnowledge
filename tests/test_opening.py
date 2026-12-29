import json

import chess
import pytest

from conftest import ROOT, fixture
from senseiknowledge import api


def test_draft_siblings():
    for language in ("en", "vi"):
        path = ROOT / "fixtures/seed" / f"{language}.json"
        lesson = json.loads(path.read_text(encoding="utf-8"))
        assert lesson["language"] == language and lesson["status"] == "draft"
        assert lesson["concept_id"] == "chess.opening.scholars_mate"
        example = lesson["example"]
        board = chess.Board(example["start_fen"])
        assert board.is_valid()
        for uci in example["moves_uci"]:
            move = chess.Move.from_uci(uci)
            assert move in board.legal_moves
            san = board.san(move)
            board.push(move)
        assert board.ply() == 7 and san == "Qxf7#" and board.is_checkmate()


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="SK-02 requires reviewed lexical evidence")
def test_opening_retrieval(client, monkeypatch):
    monkeypatch.setattr(api, "active_release", lambda engine: "fixture-r1")
    response = client.post("/v1/retrieve", json=fixture("request"))
    assert response.json() == fixture("ok")
