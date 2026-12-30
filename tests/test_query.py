"""Canonical EN–VI client labels and the legacy free-text path."""
import unicodedata

import pytest

from senseiknowledge.retrieval.query import parameters


@pytest.mark.parametrize("english,vietnamese,intent", [
    ("passed pawn definition", "tốt thông định nghĩa", "definition"),
    ("Scholar’s Mate explanation", "chiếu hết bốn nước giải thích", "explanation"),
    ("passed pawn defense", "chốt thông phòng thủ", "defense"),
    ("opening traps example", "bẫy khai cuộc ví dụ", "example"),
    ("castling rules", "nhập thành luật", "rules"),
    ("rook endgame strategy", "tàn cuộc xe chiến thuật", "strategy"),
    ("cannon rules", "quân pháo luật", "rules"),
    ("threefold repetition rules", "lặp lại ba lần luật", "rules"),
    ("king opposition", "đối vua", ""),
    ("chess opening", "khai cuộc", ""),
    ("endgame", "tàn cuộc", ""),
    ("checkmate", "chiếu hết", ""),
    ("stalemate", "hết nước đi", ""),
    ("xiangqi", "cờ tướng", ""),
])
def test_client_queries(english, vietnamese, intent):
    en = parameters(english)
    vi = parameters(unicodedata.normalize("NFD", vietnamese.upper()))
    assert en["allowed"] and vi["allowed"]
    assert en["intent"] == vi["intent"] == intent
    assert en["labels"] == vi["labels"] and en["labels"]
    assert en["query"] == vi["query"]


@pytest.mark.parametrize("query", [
    "How frequently is Scholar's Mate played?", "Tỷ lệ thắng của bẫy khai cuộc",
    "Làm sao để ngăn?", "definition", "phòng thủ", "ví dụ", "😀", "the",
])
def test_no_usable_query(query):
    assert not parameters(query)["allowed"]


def test_topic_terms_are_separate_from_intent_and_aliases():
    plan = parameters("tốt thông phòng thủ")
    assert plan["query"] == parameters("tốt thông")["query"]
    assert "phong" not in plan["query"] and "thu" not in plan["query"]
    assert "tan cuoc" not in parameters("tàn cuộc xe")["labels"]
    assert "chieu het" not in parameters("chiếu hết bốn nước")["labels"]
    assert not parameters("Sicilian Defense")["named"]
    assert parameters("Sicilian Defense")["allowed"]


def test_named_pattern_follows_ky_explanation_cue():
    for query in ("What is Scholar’s Mate?", "Chiếu hết bốn nước là gì?"):
        assert parameters(query)["intent"] == "explanation"
