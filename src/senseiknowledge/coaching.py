"""Build aligned, replayable teaching notes from verified v2 evidence."""
from functools import lru_cache
import json
from pathlib import Path
import re

import chess

from .ingest import digest
from .teaching import PIECES

THEMES = {
    "mate": (("Mating net", "Lưới chiếu hết"),
             ("Which escape squares are missing?", "Vua thiếu những ô thoát nào?"),
             ("Check king moves, captures of the attacker and blocks.", "Xét lần lượt đường vua chạy, cách bắt quân chiếu và cách chắn chiếu.")),
    "race": (("Pawn race", "Cuộc đua tốt"),
             ("Which pawn needs attention first?", "Cần chú ý tốt nào trước?"),
             ("Count moves to promotion and include king moves and checks.", "Đếm số nước đến ô phong cấp, tính cả đường đi của vua và các nước chiếu.")),
    "tempo": (("Gaining time", "Giành nhịp"),
              ("Can one move create a second threat?", "Có thể tạo thêm mối đe dọa nào trong cùng một nước?"),
              ("After each forced response, look for a newly exposed target.", "Sau mỗi nước đáp bắt buộc, hãy tìm mục tiêu vừa lộ ra.")),
    "exchange": (("Calculating exchanges", "Tính chuỗi đổi quân"),
                 ("Who will make the last capture?", "Bên nào sẽ bắt quân cuối cùng?"),
                 ("Follow the entire exchange before evaluating the position.", "Tính hết chuỗi bắt lại rồi mới đánh giá thế cờ.")),
    "defense": (("Counterplay", "Đòn phản công"),
                ("What is the most urgent threat to your plan?", "Nước đáp nào có thể phá kế hoạch của bạn?"),
                ("Before committing, test the opponent’s checks and captures.", "Trước khi quyết định, hãy xét các nước chiếu và bắt quân của đối thủ.")),
    "battery": (("Coordinating pieces", "Phối hợp quân"),
                ("Which pieces can support each other?", "Những quân nào có thể hỗ trợ nhau?"),
                ("Trace the line behind the front piece to find its support.", "Nhìn dọc đường đi phía sau quân đứng trước để tìm quân yểm trợ.")),
    "fork": (("Double attack", "Tấn công kép"),
             ("Can you attack two targets at once?", "Bạn có thể tấn công hai mục tiêu cùng lúc không?"),
             ("Check whether the opponent can save both targets in one move.", "Kiểm tra xem đối thủ có thể cứu cả hai mục tiêu trong một nước không.")),
    "clearance": (("Opening lines", "Mở đường"),
                  ("Which piece is blocking a useful line?", "Quân nào đang chắn đường tấn công?"),
                  ("After a move, inspect the square it vacated as well as its destination.", "Sau mỗi nước đi, hãy xem cả ô vừa bỏ trống lẫn ô vừa đến."))
}


@lru_cache(maxsize=1)
def notes():
    path = Path(__file__).resolve().parents[2]/"fixtures"/"coaching"/"notes.json"
    return json.loads(path.read_text("utf8"))


def key_for(example):
    return digest((example["start_fen"]+" "+" ".join(example["moves_uci"])).encode())


def explain(example, evidence):
    f = evidence["facts"]
    note = notes().get(evidence["meta"]["id"])
    if note and note["position"] == key_for(example):
        coordinates = r"(?<![a-z])[a-h][1-8]|(?<=[KQRBNx])[a-h][1-8]"
        if sorted(re.findall(coordinates, note["en"])) != sorted(re.findall(coordinates,note["vi"])):
            raise ValueError("translation_coordinates")
        return note["theme"], (note["en"], note["vi"]), "position"
    if f["mate"]:
        final = chess.Board(f["final"])
        king = final.king(final.turn)
        blockers = chess.SquareSet(chess.BB_KING_ATTACKS[king] & final.occupied_co[final.turn])
        occupied = ", ".join(chess.square_name(s) for s in blockers)
        checkers = ", ".join(chess.square_name(s) for s in final.checkers())
        k = chess.square_name(king)
        en = f"The check comes from {checkers}. The king on {k} has no safe move."
        vi = f"Đòn chiếu xuất phát từ {checkers}. Vua ở {k} không còn nước đi an toàn."
        if occupied:
            en += f" Its own pieces occupy {occupied}."
            vi += f" Quân cùng bên chiếm các ô {occupied}."
        if len(final.checkers()) == 1:
            s = next(iter(final.checkers()))
            guards = ", ".join(chess.square_name(x) for x in final.attackers(not final.turn, s))
            if guards and chess.square_distance(s, king) == 1:
                en += f" The checking piece is protected from {guards}."
                vi += f" Quân chiếu được bảo vệ từ {guards}."
        return "mate", (en, vi), "board"
    for event in f["events"]:
        if len(event["targets"]) >= 2:
            targets = event["targets"][:2]
            m = event["move"]
            a, b = (PIECES[0][p]+" "+s for s,p in targets)
            c, d = (PIECES[1][p]+" "+s for s,p in targets)
            return "fork", (f"{m} attacks both the {a} and the {b}. Follow the reply to see which target remains.",
                            f"{m} cùng lúc nhắm vào {c} và {d}. Xem nước đáp để biết mục tiêu nào còn bị đe dọa."), "board"
    moves = f["san"]
    if len(moves) >= 3:
        en = f"After {moves[0]}, calculate the reply {moves[1]} before choosing {moves[2]}."
        vi = f"Sau {moves[0]}, hãy tính đến nước đáp {moves[1]} trước khi chọn {moves[2]}."
    else:
        en, vi = f"Test the consequences of {moves[0]}.", f"Hãy thử tính hệ quả của {moves[0]}."
    if f["delta"]:
        return "exchange", (en+f" The material change for the solver is {f['delta']:+d} using 1/3/3/5/9.",
                            vi+f" Chênh lệch vật chất của bên giải thay đổi {f['delta']:+d} điểm theo thang 1/3/3/5/9."), "board"
    return "defense", (en, vi), "general"


def score(value, vi):
    if not re.fullmatch(r"#?[+-]?\d+", value):
        raise ValueError("invalid_engine_score")
    if value.startswith("#"):
        n = int(value[1:])
        if n > 0:
            return f"chiếu hết sau {n} nước" if vi else f"mate in {n}"
        return f"bị chiếu hết sau {-n} nước" if vi else f"mated in {-n}"
    return f"{int(value)/100:+.2f}"


def contrast(example, evidence, vi):
    first = evidence["analysis"][0]
    played = first["played"]
    other = next((c for c in first["candidates"] if c["move"] != played["move"]), None)
    mates = evidence["facts"]["mates"]
    if len(mates)>1:
        return ("Các nước chiếu hết ngay" if vi else "All immediate mates")+" · "+", ".join(mates)
    if not other:
        if evidence["facts"]["legal"] != 1:
            raise ValueError("missing_alternative")
        return "Đây là nước hợp lệ duy nhất." if vi else "This is the only legal move."
    board = chess.Board(example["start_fen"])
    tokens = [t for t in other["pv"].split() if not t.endswith(".")]
    if not tokens:
        raise ValueError("wrong_variation")
    consequence = ""
    for i, token in enumerate(tokens):
        move = board.parse_san(token.split("...")[-1])
        if not move or (i == 0 and move.uci() != other["move"]):
            raise ValueError("wrong_variation")
        if i % 2 and not consequence:
            reply = board.san(move)
            if board.is_capture(move):
                victim = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(move.to_square)
                piece = PIECES[vi][victim]
                consequence = f" Đối thủ dùng {reply} bắt {piece}." if vi else f" The opponent plays {reply} to take the {piece}."
            elif board.gives_check(move):
                consequence = f" Đối thủ chiếu lại bằng {reply}." if vi else f" The opponent checks with {reply}."
        board.push(move)
    a,b = score(played["score"],vi),score(other["score"],vi)
    result = f"{played['san']} ({a}) · {other['san']} ({b})"
    if "#" not in played["score"]+other["score"]:
        diff = int(played["score"])-int(other["score"])
        if abs(diff) >= 50:
            better = played["san"] if diff>0 else other["san"]
            gap = f"{abs(diff)/100:.2f}"
            comparison = (f"Stockfish đánh giá {better} cao hơn khoảng {gap} đơn vị tốt." if vi
                          else f"Stockfish favors {better} by about {gap} pawn units.")
        else:
            comparison = "Stockfish · "+result
    else:
        comparison = "Stockfish · "+result
    if vi:
        return f"Biến khác · {other['pv']}.{consequence}\n{comparison}"
    return f"Alternative · {other['pv']}.{consequence}\n{comparison}"


def build(pair, evidence):
    example = pair[0]["example"]
    theme, explanation, origin = explain(example, evidence)
    f = evidence["facts"]
    title, question, tip = THEMES[theme]
    editions = []
    for item in pair:
        vi = item["language"] == "vi"
        side = ("Đen" if vi else "Black") if f["side"]=="black" else ("Trắng" if vi else "White")
        board = chess.Board(evidence["meta"]["original_fen"])
        setup = board.san(board.parse_uci(evidence["meta"]["setup"]))
        intro = f"Sau {setup}, đến lượt {side}." if vi else f"After {setup}, {side} to move."
        parts = [intro+" "+question[vi], ("Lời giải" if vi else "Solution")+" · "+f["line"],
                 explanation[vi]]
        if len(f["san"]) > 1:
            n = f["events"][0]["replies"]
            reply = f["san"][1]
            if n == 1:
                parts.append(f"{reply} là nước đáp hợp lệ duy nhất." if vi else f"{reply} is the only legal reply.")
        parts.extend([contrast(example,evidence,vi), ("Ghi nhớ" if vi else "Takeaway")+" · "+tip[vi]])
        aliases = list(dict.fromkeys([title[vi], *item["aliases"]]))[:32]
        editions.append(item | dict(revision=3, aliases=aliases, title=f"{title[vi]} · {side} · {evidence['meta']['id']}",
                                    text="\n\n".join(parts)))
    return editions, theme, origin
