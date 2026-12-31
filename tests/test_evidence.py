import pytest

from senseiknowledge.retrieval.query import parameters
from senseiknowledge.contracts import Hit, Lookup
from senseiknowledge.retrieval.evidence import preview


@pytest.mark.parametrize("query,alias", [
    ("Khi mã chiếu hết ngạt thì ai chắn đường thoát?", "chieu ngat"),
    ("Which pieces are in a smothered mate?", "chieu het ngat"),
    ("May I move a pinned bishop?", "ghim tuyet doi"),
    ("Vì sao khó đỡ đòn chĩa mã?", "knight fork"),
    ("Explain the discovered check", "chieu mo"),
    ("Vua có thể nhập thành không?", "castling"),
    ("Can we castle after a king move?", "nhap thanh"),
    ("Can I take en passant?", "bat tot qua duong"),
    ("Tốt bắt qua đường có cần đi ngay?", "en passant"),
])
def test_specific_subject(query, alias):
    plan = parameters(query)
    assert plan["allowed"] and alias in plan["labels"]
    assert "chieu het" not in plan["labels"]


@pytest.mark.parametrize("query", [
    "How often does a fork succeed?", "Bao nhiêu % ván có đòn xiên?",
    "Is Chess960 castling a known opening?", "Đòn chĩa mã có hay gặp không?",
    "Can I capture the king with a fork?", "Làm sao bắt vua bằng đòn chĩa mã?",
    "What's the best move in my live game?", "Ván đang chơi nên đi nước nào?",
])
def test_blocked_requests(query):
    assert not parameters(query)["allowed"]


def test_positions_and_natural_defense_are_distinct():
    plan = parameters("Vì sao tốt f6 chắn chiếu khi hậu từ e5 sang c7?")
    assert plan["allowed"] and plan["squares"] == ["c7", "e5", "f6"]
    assert parameters("Qb4+ and Qxb2")["squares"] == ["b2", "b4"]
    assert parameters("Can I stop a passed pawn at e7?")["intent"] == "defense"
    assert not parameters("Làm sao để ngăn?")["allowed"]


@pytest.mark.parametrize("query", [
    "underpromotion at b8", "promotes on a1", "Tốt phong hậu", "phong cap", "exd8=R+",
])
def test_promotion_evidence(query):
    assert parameters(query)["promotion"]
    assert not parameters("Vì sao vua phòng thủ ô b8?")["promotion"]


def test_san_and_case_sensitive_puzzle_codes():
    assert parameters("Why Qxb2 after Qb4+?")["moves"] == ["qb4", "qxb2"]
    assert parameters("Lichess puzzle 000Sa")["puzzle"] == "000Sa"
    assert not parameters("Lichess 000Sa and Lichess 000SA")["allowed"]
    assert parameters("What is a pin?")["theory"]
    assert not parameters("pin example")["theory"]
    assert parameters("Xem biến khác sau Qe5+")["alternative"]


def test_no_invented_citation_or_unreplayed_move():
    request = Lookup(request_id="test-preview", language="en", domain="chess",
                     query="What is a passed pawn?")
    hit = Hit(concept_id="chess.pawn", revision=1, chunk_id="chess.pawn.en.r1.c01",
              domain="chess", language="en", title="Passed pawn", text="A verbatim excerpt.",
              source_id="source", attribution="Original")
    response = preview(request, [hit])
    assert response["excerpt"] == hit.text
    assert "you [1]" in response["message"]
    assert response["citation"]["revision"] == 1
    for change in [dict(language="vi"), dict(domain="xiangqi"), dict(revision=2),
                   dict(attribution=" "), dict(example=dict(variant="standard",
                        start_fen="invalid", moves_uci=["e2e4"], claim="legal"))]:
        invalid = Hit.model_validate(hit.model_dump(exclude_none=True) | change)
        declined = preview(request, [invalid])
        assert declined["status"] == "invalid" and declined["citation"] is None
        assert "excerpt" not in declined
    vague = request.model_copy(update={"query": "How does the knight win a rook?"})
    assert preview(vague, [hit])["status"] == "ambiguous"
    unsupported = request.model_copy(update={"query": "How often is a pawn passed?"})
    assert preview(unsupported, [hit])["status"] == "unsupported"
