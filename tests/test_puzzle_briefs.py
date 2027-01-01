"""SK-06.9E publication boundaries and question routing."""
from pathlib import Path
import json
import pytest

from senseiknowledge.retrieval.query import parameters


@pytest.mark.parametrize("query", [
    "Trong bài Lichess 00008, Trắng cần hóa giải mối đe dọa nào trước khi ăn xe e7?",
    "Thầy chỉ cho con cách hai xe và mã phối hợp chiếu hết trong bài Lichess 001KR nhé.",
    "What is the strategy in Lichess 0000D?",
])
def test_public_puzzle_priority(query):
    plan = parameters(query)
    assert plan["puzzle"] and plan["allowed"] and not plan["labels"] and not plan["intent"]
    if "e7" in query:
        assert plan["squares"] == ["e7"]


@pytest.mark.parametrize("query,alias", [
    ("Why insert an in-between check instead of recapturing?", "zwischenzug"),
    ("Giải thích nước chiếu xen giữa", "zwischenzug"),
    ("Luật hòa 50 nước trong cờ vua", "fifty move rule"),
    ("Fifty-move draw rule", "luat 50 nuoc"),
])
def test_named_subjects(query, alias):
    assert alias in parameters(query)["labels"]


def test_brief_attaches_once_only_to_matching_revisions():
    from senseiknowledge.puzzle_briefs import proposal
    brief = json.loads(Path("fixtures/coaching/ky_briefs.json").read_bytes())
    assert len(brief) == 99 and "001w5" not in brief
    concept = "lichess.puzzle.3030303038"
    pair = [dict(language=lang, concept_id=concept, revision=3, text="Original.",
                 source_id="feed-fixture", title="Puzzle · 00008", aliases=["00008"],
                 example={"moves_uci":["e2e4"]}) for lang in ("en", "vi")]
    for item, value in zip(pair, proposal(pair, brief), strict=True):
        assert value.startswith("Lichess 00008 · ") and value.endswith("\n\nOriginal.")
        assert item["text"] == "Original."
    for override in ({"language":"en"}, {"revision":4}, {"source_id":"other"},
                     {"example":{}}, {"aliases":["0000D"]}, {"text":"Lichess 00008 · done"}):
        with pytest.raises(ValueError):
            proposal([pair[0], pair[1] | override], brief)
