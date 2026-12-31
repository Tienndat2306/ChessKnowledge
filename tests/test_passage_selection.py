"""Retrieval regressions for the SK-06.9A labels and reviewed evidence."""
import pytest

from senseiknowledge.contracts import Hit, Lookup
from senseiknowledge.retrieval.evidence import preview
from senseiknowledge.retrieval.query import parameters


@pytest.mark.parametrize("query", [
    "Lichess 001w5", "LICHESS #001w5", "bài tập 001w5", "bai tap 001w5",
    "Lichess puzzle #001w5", "001w5", "Why sacrifice in Lichess 001w5?",
])
def test_puzzle_identity(query):
    plan = parameters(query)
    assert plan["allowed"] and plan["puzzle"] == "001w5"
    assert plan["puzzle_concept"] == "lichess.puzzle.3030317735"


@pytest.mark.parametrize("query", [
    "Lichess 001KR or 001kr", "Lichess #000Sa, 00347", "Lichess 001KR / 001kr",
    "Lichess 001KR-other", "Lichess 001KR6", "Lichess 001KR_more",
    "What is the difference between a knight fork and a skewer?",
    "So sánh chiếu mở và chiếu hết ngạt", "Lichess #001KR win rate",
])
def test_no_automatic_choice(query):
    assert not parameters(query)["allowed"]


@pytest.mark.parametrize("query,alias", [
    ("Nước đi trung gian", "zwischenzug"), ("Giải thích về ghim", "pin"),
    ("How do knight forks work?", "knight fork"),
    ("Smothered checkmates", "chieu het ngat"),
    ("Discovered checks", "chieu mo"),
])
def test_localized_tactics(query, alias):
    assert alias in parameters(query)["labels"]


def show(query, body, key="chess.concept", lang="en"):
    req = Lookup(request_id="test-passage", language=lang, domain="chess", query=query)
    hit = Hit(concept_id=key, revision=3, chunk_id=f"{key}.{lang}.r3.c01",
              domain="chess", language=lang, title="Topic", text=body,
              source_id="synthetic", attribution="Test")
    return preview(req, [hit])


def test_exact_puzzle_id_cannot_cite_another_puzzle():
    result = show("Lichess 001KR", "Some text.", "lichess.puzzle.3030317735")
    assert result["status"] == "invalid" and not result["citation"]


def test_contiguous_focus_keeps_context_and_language():
    first = "Đòn chĩa mã tấn công hai mục tiêu. Đối thủ phải đỡ chiếu."
    body = first + "\n\nVí dụ trên bàn cờ. Mã đi đến c7."
    view = show("đòn chĩa mã giải thích", body, lang="vi")
    assert view["excerpt"] == body and view["focus"] == first
    assert view["focus"] in view["excerpt"]
    for warning in ("Only if the knight is safe.", "Unless the rook can pin the knight."):
        full = "A knight fork attacks two targets.\n\n" + warning
        assert show("knight fork explanation", full)["focus"] == full


def test_puzzle_mainline_and_alternative_remain_distinct():
    main = "Solution · 1. Qh7+ Kxh7 2. g8=Q#\n\nThe sacrifice frees the square."
    side = "Alternative · 1. Qg6 Qa2+\nStockfish · Qg6 (-2.11)"
    body = "White to move.\n\n" + main + "\n\n" + side + "\n\nTakeaway · Compare checks."
    key = "lichess.puzzle.3030317735"
    assert show("Lichess 001w5", body, key)["focus"] == main
    assert show("Lichess 001w5 alternative", body, key)["focus"] == side
    assert show("Lichess 001w5", body, key)["excerpt"] == body
