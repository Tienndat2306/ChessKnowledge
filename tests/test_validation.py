import json
import unicodedata

import pytest

from conftest import ROOT, fixture
from senseiknowledge.contracts import Example
from senseiknowledge.indexing import chunks, fold, passages
from senseiknowledge.ingest import parse, read_file
from senseiknowledge.validation import parse_pgn, replay

PGN = '[Result "1-0"]\n\n1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0'


def test_pgn_and_json_have_same_verified_example():
    example = parse_pgn(PGN, "checkmate")
    assert example.model_dump() == fixture("ok")["hits"][0]["example"]
    record = replay(example)
    assert record["moves_san"][-1] == "Qxf7#"
    assert record["side_to_move"] == "black"
    draft = json.loads((ROOT / "fixtures/seed/en.json").read_text(encoding="utf8"))
    del draft["example"]
    draft.update(pgn=PGN, claim="checkmate")
    assert parse(json.dumps(draft).encode(), "lesson.json").example == example


@pytest.mark.parametrize("pgn", [
    PGN.replace("Qxf7#", "Qxf7+"), PGN.replace("e4", "e5"),
    PGN.replace("1-0", "0-1"), PGN + " garbage", PGN.replace("Nc6", "Nc6 (2... d6)"),
    '[Variant "Xiangqi"]\n' + PGN, "1. e4 *", "1. -- *",
])
def test_invalid_pgn(pgn):
    with pytest.raises(ValueError):
        parse_pgn(pgn, "checkmate")


@pytest.mark.parametrize("change", [
    {"claim": "check"}, {"claim": "forced_mate"}, {"start_fen": "8/8/8/8/8/8/8/8 w - - 0 1"},
    {"moves_uci": ["e2e4"]}, {"moves_uci": ["e2e4"] * 41},
])
def test_invalid_claim(change):
    with pytest.raises(ValueError):
        replay(Example.model_validate(fixture("ok")["hits"][0]["example"] | change))


def test_nfc_and_search_keys():
    original = "Đòn bẫy nhập cuộc"
    draft = json.loads((ROOT / "fixtures/seed/vi.json").read_text(encoding="utf8"))
    draft.pop("text")
    raw = "---\n" + json.dumps(draft) + "\n---\n## " + unicodedata.normalize("NFD", original)
    lesson = parse(raw.encode(), "lesson.md")
    assert lesson.text == original
    assert fold(lesson.text) == "don bay nhap cuoc"


def test_bounded_inputs_and_passages(tmp_path):
    body = "Một bài học. " * 400
    assert all(0 < len(s) <= 1200 for s in passages(body))
    assert " ".join(passages(body)) == body.strip()
    path = tmp_path / "large.md"
    path.write_bytes(b"a" * 262145)
    with pytest.raises(ValueError):
        read_file(path)


@pytest.mark.parametrize("intents", [["statistics"], ["defense", "defense"], "rules", ["other"]])
def test_invalid_lesson_intents(intents):
    draft = json.loads((ROOT / "fixtures/seed/en.json").read_text("utf8"))
    with pytest.raises(ValueError):
        parse(json.dumps(draft | {"intents": intents}).encode(), "lesson.json")


def test_intent_must_describe_the_returned_passage():
    draft = json.loads((ROOT / "fixtures/seed/en.json").read_text("utf8"))
    draft.update(text="A long lesson. " * 110, intents=["strategy"], example=None)
    with pytest.raises(ValueError, match="keep_intents_in_one_excerpt"):
        list(chunks(parse(json.dumps(draft).encode(), "lesson.json")))
