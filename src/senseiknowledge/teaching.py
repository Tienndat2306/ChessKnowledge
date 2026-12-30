"""Generate both editions from the same checked chess events."""
from .puzzle_engine import choices

PIECES = (("", "pawn", "knight", "bishop", "rook", "queen", "king"),
          ("", "tốt", "mã", "tượng", "xe", "hậu", "vua"))
LABELS = {
    "mate": ("Checkmate", "Chiếu hết"), "promotion": ("Promotion", "Phong cấp"),
    "double": ("Double check", "Chiếu đôi"), "pins": ("Absolute pin", "Ghim tuyệt đối"),
    "fork": ("Double attack", "Tấn công kép"), "check": ("Giving check", "Nước chiếu"),
    "captured": ("Captures", "Bắt quân"), "material": ("Counting material", "Tính chênh lệch quân"),
    "replies": ("Candidate moves", "Nước đi ứng viên")
}
QUESTIONS = {
    "mate": ("Can the king escape, block the check or take the attacker?",
             "Vua có đường chạy không? Có thể chắn đường chiếu hoặc bắt quân chiếu không?"),
    "promotion": ("Which pawn can reach the last rank?", "Tốt nào có thể tiến đến hàng cuối?"),
    "double": ("Can you uncover a second check?", "Bạn có thể mở đường cho quân thứ hai cùng chiếu không?"),
    "pins": ("Which piece must stay on the line to its king?", "Quân nào cần ở lại trên đường che chắn cho vua?"),
    "fork": ("Which square lets one piece attack two targets?", "Từ ô nào một quân có thể tấn công hai mục tiêu?"),
    "check": ("Which checks limit the reply?", "Nước chiếu nào hạn chế lựa chọn của đối thủ?"),
    "captured": ("Which pieces can you take in this line?", "Bạn có thể bắt quân nào trong biến này?"),
    "material": ("How does the material balance change after the exchanges?",
                 "Sau loạt đổi quân, cán cân vật chất thay đổi thế nào?"),
    "replies": ("What can your opponent play after your first move?", "Đối thủ có thể đáp lại nước đầu tiên của bạn thế nào?")
}


def edition(original, meta, f, focus, analysis):
    if focus not in choices(f):
        raise ValueError("unverified_focus")
    vi = original["language"] == "vi"
    def tr(en, vn):
        return vn if vi else en
    piece = PIECES[vi]
    side = tr("White","Trắng") if f["side"] == "white" else tr("Black","Đen")
    king = f["king"]
    intro = tr(f"{side} to move. The enemy king is on {king}.",
               f"{side} đi trước. Vua đối phương ở {king}.")
    if f["in_check"]:
        intro += tr(" You must get out of check.", " Bạn cần hóa giải nước chiếu.")
    start = f["events"][0]
    move, sq, attacker = start["move"], start["square"], piece[start["piece"]]
    if start["captured"]:
        victim = piece[start["captured"]]
        action = tr(f"{move} takes the {victim} with the {attacker}.",
                    f"Với {move}, {side} dùng {attacker} bắt {victim}.")
    else:
        action = tr(f"{move} places the {attacker} on {sq}.", f"Nước {move} đưa {attacker} đến {sq}.")
    if start["check"] and not start["mate"]:
        count = start["replies"]
        action += tr(f" The check allows {count} legal {'reply' if count == 1 else 'replies'}.", f" Có {count} cách hợp lệ để đỡ chiếu.")
    elif len(start["targets"]) == 1 and not start["mate"]:
        pos, kind = start["targets"][0]
        action += tr(f" From there it attacks the {piece[kind]} on {pos}.",
                     f" Từ đó, {attacker} tấn công {piece[kind]} ở {pos}.")
    notes = []
    for item in f["events"]:
        m, p, at = item["move"], piece[item["piece"]], item["square"]
        targets = [f"{piece[k]} {s}" for s,k in item["targets"]]
        if item["double"]:
            notes.append(tr(f"{m} gives double check. Only a king move can escape it.",
                            f"{m} là chiếu đôi. Muốn thoát chiếu, vua phải tự di chuyển."))
        if item["promotion"]:
            notes.append(tr(f"{m} promotes the pawn to a {p}.", f"{m} phong tốt thành {p}."))
        if item["pins"]:
            pin = item["pins"][0]
            notes.append(tr(f"After {m}, the piece on {pin} is pinned to its king. It cannot leave that line.",
                            f"Sau {m}, quân ở {pin} bị ghim vào vua nên không thể rời đường ghim."))
        if len(targets) >= 2 and (not item["mate"] or focus == "fork"):
            notes.append(tr(f"After {m}, the {p} on {at} attacks both {targets[0]} and {targets[1]}.",
                            f"Sau {m}, {p} ở {at} cùng lúc nhắm vào {targets[0]} và {targets[1]}."))
        if item["ply"] > 1 and item["captured"] and not item["mate"]:
            victim = piece[item["captured"]]
            notes.append(tr(f"{m} captures the {victim}.", f"{m} bắt {victim}."))
    if f["mate"]:
        end = f["san"][-1]
        outcome = tr(f"{end} is checkmate. The king is in check and there is no legal reply.",
                     f"{end} chiếu hết. Vua đang bị chiếu và không còn nước đỡ hợp lệ.")
    else:
        before, after = f["balance"], f["balance"]+f["delta"]
        outcome = tr(f"Using 1/3/3/5/9 for pawn, knight, bishop, rook and queen, the balance for {side} "
                     f"goes from {before:+d} to {after:+d} at the end of this line.",
                     f"Tính tốt, mã, tượng, xe, hậu lần lượt là 1/3/3/5/9 điểm, chênh lệch vật chất "
                     f"của {side} thay đổi từ {before:+d} thành {after:+d} khi kết thúc biến này.")
    title = "mate" if f["mate"] else next((k for k in ("promotion","double","fork","pins")
                                           if k in choices(f)), focus)
    first = analysis[0]
    other = next((v for v in first["candidates"] if v["move"] != first["played"]["move"]), None)
    compare = ""
    if len(f["mates"]) > 1:
        compare = tr("Immediate mates", "Các nước chiếu hết ngay")+" · "+", ".join(f["mates"])
    elif other:
        compare = tr("Compare this alternative from Stockfish", "Thử so sánh với biến khác do Stockfish đề xuất")
        compare += f" · {other['pv']}."
    parts = [intro+" "+QUESTIONS[focus][vi], tr("Solution", "Biến lời giải")+" · "+f["line"],
             action, outcome, compare]
    for note in notes:
        if sum(map(len,parts))+len(note)+2*len(parts) <= 1200:
            parts.insert(-2, note)
    aliases = list(dict.fromkeys([meta["id"], *[LABELS[k][vi] for k in choices(f)], *meta["themes"]]))
    return original | dict(title=f"{LABELS[title][vi]} · {side} · {meta['id']}",
                           text="\n\n".join(filter(None, parts)), intents=["example","explanation"],
                           aliases=aliases[:32])
