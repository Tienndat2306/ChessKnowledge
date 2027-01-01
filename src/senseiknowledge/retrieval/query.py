"""Interpret the optional Ky cues inside a v1 query, without importing the client."""
import re
import unicodedata

from senseiknowledge.indexing import CONFIG, fold

STOP = set("a an of to the in is can i how do against what and my for me con em thay cho ve "
           "trong co the mot nhung la nao toi o va hay gi duoc khong hoc muon".split())

# Each family contains complete names, never isolated words from an intent.
# These are lookup keys only. The SQL language and domain filters still apply.
TACTICS = (
    ("smothered mate", "smothered checkmate", "smothered checkmates", "smothered mates", "chiếu hết ngạt", "chiếu ngạt"),
    ("knight fork", "knight forks", "fork", "forks", "đòn chĩa mã", "chĩa đôi", "đòn chĩa"),
    ("pin", "pins", "pinned", "absolute pin", "relative pin", "ghim quân",
     "ghim tuyệt đối", "ghim tương đối", "ghim", "bị ghim"),
    ("skewer", "skewers", "skewering", "đòn xiên", "xiên quân"),
    ("discovered attack", "discovered check", "discovered checks", "tấn công mở", "chiếu mở"),
    ("zwischenzug", "intermediate move", "in-between move", "in-between check", "intermezzo",
     "nước trung gian", "nước đi trung gian", "nước xen giữa", "nước chiếu xen giữa", "chiếu trung gian"),
)
FAMILIES = TACTICS + (
    ("scholar's mate", "scholars mate", "four-move mate", "4-move mate",
     "chiếu hết bốn nước", "chiếu hết trong bốn nước", "chiếu hết 4 nước"),
    ("opening traps", "opening trap", "bẫy khai cuộc", "bẫy nhập cuộc"),
    ("passed pawn", "passed pawns", "tốt thông", "chốt thông"),
    ("king opposition", "opposition", "đối vua", "đối đỉnh"),
    ("rook endgame", "rook ending", "rook endings", "tàn cuộc xe"),
    ("castling", "castle", "nhập thành"),
    ("en passant", "bắt tốt qua đường", "bắt qua đường"),
    ("fifty move rule", "fifty move", "50 move", "luật 50 nước", "hòa 50 nước", "50 nước",
     "luật năm mươi nước", "hòa năm mươi nước"),
    ("lucena", "lucena position", "thế lucena"),
    ("stalemate", "hết nước đi"),
    ("threefold repetition", "lặp lại ba lần"),
    ("checkmate", "chiếu hết"),
    ("endgame", "tàn cuộc"),
    ("chess opening", "khai cuộc"),
    ("cannon", "quân pháo"),
    ("xiangqi", "cờ tướng"),
)
NAMES = {fold(name): family for family in FAMILIES for name in family}
CUES = {
    "definition": ("definition", "dinh nghia"),
    "explanation": ("explanation", "giai thich"),
    "defense": ("defense", "defence", "phong thu"),
    "example": ("example", "vi du"),
    "rules": ("rules", "luat"),
    "strategy": ("strategy", "chien thuat"),
}
SUFFIXES = {cue: intent for intent, cues in CUES.items() for cue in cues}
STATS = re.compile(r"\b(?:often|popular|popularity|most common|how common|commonly|frequen(?:cy|tly)|"
                   r"percent|phan tram|hay gap|thuong gap|how many games|bao nhieu van|"
                   r"statistics|percentage|win rate|tan suat|thong ke|pho bien|(?:thuong|hay) (?:su )?dung|"
                   r"thuong choi|ty le|ti le|bao nhieu phan tram)\b")
DEFENSE = re.compile(r"\b(?:defend(?:ing)? against|prevent|counter|stop|blockade|avoid|"
                     r"doi pho|hoa giai)\b")
VI_DEFENSE = {"ngan": "ngăn", "chan": "chặn", "chong": "chống"}
UNSUPPORTED = re.compile(
    r"\b(?:chess ?960|fischer random|bronstein|tournament|trong tai|giai dau|"
    r"live game|ongoing game|van dang (?:choi|dau)|"
    r"(?:capture|take|capturing) (?:the |my |their |your |opponent s )?king|bat vua)\b")
SQUARE = re.compile(r"(?:[kqrbn]?[a-h1-8]?x?)?([a-h][1-8])")
# Use the same pattern in Python and PostgreSQL. Square overlap alone can
# retrieve a different tactic on the back rank when the puzzle is unpublished.
PROMOTION = (r"(?:^|[^a-z0-9])(?:(?:under)?promot(?:e[ds]?|ing|ions?)|"
             r"phong (?:cấp|cap|hậu|hau|xe|tượng|tuong|mã|ma)|"
             r"(?:[a-h]x)?[a-h][18]=[qrbn])(?:[^a-z0-9]|$)")
PUZZLE = re.compile(
    r"(?:\b(?:lichess(?:\s+(?:puzzle|exercise))?|puzzle|exercise|bài tập|bai tap)\s+#?|^)"
    r"((?-i:[A-Za-z0-9]{5}))(?=$|[\s.,;:!?)\]])", re.I)
OTHER_CODE = re.compile(r"(?:\b(?:and|or|vs|và|hoặc|với)\b|[,/])\s*#?([A-Za-z0-9]{5})\b", re.I)
NATURAL = (
    (r"examples|illustrate|minh hoa", "example"),
    (r"legal|allowed|khi nao|quy tac|an quan", "rules"),
    (r"explain|why|tai sao|vi sao", "explanation"),
    (r"what is|what are|define|la gi|the nao la", "definition"),
    (r"how|lam sao|cach|nhu the nao", "strategy"),
)


def has_defense(phrase, raw, family):
    """Match defense cues without letting accented Vietnamese homographs collide."""
    if DEFENSE.search(phrase):
        return True
    nfc = unicodedata.normalize("NFC", raw if raw is not None else phrase).casefold()
    for word in re.findall(r"[^\W_]+", nfc):
        folded = fold(word)
        expected = VI_DEFENSE.get(folded)
        if expected and word in (expected, folded):
            if folded == "chan" and family in TACTICS:
                continue
            return True
    return False


def subject(phrase, raw=None):
    """Prefer a complete client label, then a known name in a longer question."""
    if phrase in NAMES:
        return NAMES[phrase], ""
    if (phrase in SUFFIXES or phrase in ("draw", "hoa co")
            or STATS.search(phrase) or UNSUPPORTED.search(phrase)):
        return (), "unsupported"
    for cue, intent in SUFFIXES.items():
        if phrase.endswith(" " + cue):
            name = phrase.removesuffix(" " + cue)
            if name in NAMES:
                return NAMES[name], intent
    padded = f" {phrase} "
    families = [group for group in FAMILIES if any(f" {fold(name)} " in padded for name in group)]
    if sum(group in TACTICS for group in families) > 1:
        return (), "unsupported"
    family = families[0] if families else ()
    if has_defense(phrase, raw, family):
        return family, "defense"
    if family:
        for cue, intent in SUFFIXES.items():
            if f" {cue} " in padded:
                return family, intent
        for pattern, intent in NATURAL:
            if re.search(rf"\b(?:{pattern})\b", phrase):
                if family in TACTICS and intent in ("strategy", "rules"):
                    return family, "explanation"
                # Ky treats "What is Scholar's Mate?" as a request to explain the pattern.
                if intent == "definition" and family == NAMES["scholar s mate"]:
                    return family, "explanation"
                return family, intent
    return family, ""


def parameters(query):
    phrase = fold(query)
    titles, intent = subject(phrase, query)
    coords = {word: m[1] for word in phrase.split() if (m := SQUARE.fullmatch(word))}
    squares = sorted(set(coords.values()))
    moves = sorted(word for word in coords if len(word) > 2)
    raw = unicodedata.normalize("NFC", query.strip())
    codes = {m[1] for m in PUZZLE.finditer(raw)
             if any(c.isdigit() for c in m[1]) or "lichess" in m[0].lower()}
    if codes:
        codes.update(code for code in OTHER_CODE.findall(raw) if any(c.isdigit() for c in code))
    puzzle = next(iter(codes)) if len(codes) == 1 else ""
    if puzzle and intent != "unsupported":
        # The public ID identifies one whole annotated puzzle. Motifs and verbs
        # in the learner's question are not separate requested lessons.
        titles, intent = (), ""
    if not puzzle and "lichess" in phrase.split():
        intent = "unsupported"
    if squares and not titles and intent == "defense" and "chan" in phrase.split():
        intent = ""
    if "%" in query or len(codes) > 1:
        intent = "unsupported"
    labels = sorted({fold(name) for name in titles})
    terms = sorted(set(phrase.split()) - STOP)
    # Use the existing GIN index to identify candidates. Require the complete
    # label separately so that a sequence spread across several aliases fails.
    if puzzle:
        tsquery = puzzle.lower()
    elif labels:
        tsquery = " | ".join("(" + " & ".join(label.split()) + ")" for label in labels)
    else:
        tsquery = " | ".join(terms)
    return dict(phrase=f" {phrase} ", terms=terms, query=tsquery, labels=labels, squares=squares,
                moves=moves, puzzle=puzzle,
                puzzle_concept="lichess.puzzle." + puzzle.encode("ascii").hex() if puzzle else "",
                promotion=PROMOTION if re.search(PROMOTION, query.casefold()) else "",
                theory=titles in TACTICS and not squares and not puzzle
                and intent in ("", "explanation", "definition"),
                alternative=bool(re.search(r"\b(alternative|sideline|bien khac|bien phu)\b", phrase)),
                titles=list(titles) or [query.strip().casefold()], intent=intent, named=bool(labels),
                allowed=bool(tsquery) and intent != "unsupported" and (not intent or bool(labels)),
                legacy=intent in CONFIG["legacy_intents"], minimum=CONFIG["min_terms"],
                two_terms=len(terms) == 2)
