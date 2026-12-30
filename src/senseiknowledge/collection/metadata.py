"""Conservative bilingual suggestions. Explicit spreadsheet columns take precedence."""
from collections import Counter
from itertools import chain
import re

from senseiknowledge.indexing import fold, passages

TOPICS = {
    "tactics": ("fork", "pin", "skewer", "tactic", "tactics", "don doi", "ghim", "xien", "chien thuat", "double attack"),
    "endgame": ("endgame", "opposition", "promotion", "passed pawn", "tan cuoc", "doi vua", "phong cap", "tot thong"),
    "opening": ("opening", "gambit", "develop", "khai cuoc", "khai trien", "phat trien quan"),
    "rules": ("rules", "legal", "stalemate", "en passant", "luat", "hop le", "het nuoc di", "bat tot qua duong"),
    "middlegame": ("middlegame", "trung cuoc", "open file", "cot mo"),
    "strategy": ("strategy", "positional", "weak square", "chien luoc", "the tran", "o yeu"),
}
CUES = {
    "definition": ("is a", "is an", "means", "definition", "la", "khai niem", "dinh nghia"),
    "explanation": ("because", "why", "therefore", "boi vi", "vi sao", "giai thich", "do do"),
    "defense": ("defend", "avoid", "defense", "prevent", "phong thu", "tranh", "ngan chan"),
    "example": ("example", "for instance", "vi du", "minh hoa"),
    "rules": TOPICS["rules"],
    "strategy": TOPICS["strategy"] + ("plan", "should", "ke hoach", "nen"),
}
STOP = set("the a an for by with in are is this that it or to of from if and as your can be on "
           "là của cho khi có và một các để thì được những ở từ vào không với trong sẽ bằng".split())


def score(value, words):
    return sum(value.count(" "+word+" ") for word in words)


def language(text, fallback):
    v = " "+fold(text)+" "
    vi = score(v, ("la", "cua", "mot", "khi", "voi", "nuoc", "quan", "tot", "vua", "co", "va", "trong"))
    en = score(v, ("a", "the", "on", "is", "and", "pawn", "king", "move", "to", "rook", "chess", "with"))
    if re.search("[ăâđêôơưạ-ỹ]", text.lower()):
        vi += 3
    return fallback if vi == en else "vi" if vi > en else "en"


def suggest(title, body, fallback="strategy", level="beginner"):
    v = " "+fold(title+" "+title+" "+body)+" "
    topic = max(TOPICS, key=lambda key: score(v, TOPICS[key]))
    if not score(v, TOPICS[topic]):
        topic = fallback
    if score(v, ("advanced", "zugzwang", "triangulation", "nang cao", "tam giac hoa")):
        level = "advanced"
    elif score(v, ("intermediate", "trung cap", "combination", "phoi hop")):
        level = "intermediate"
    elif score(v, ("beginner", "basic", "co ban", "nhap mon")):
        level = "beginner"
    terms = re.findall(r"[^\W\d_]+", body.lower())
    counts = Counter(w for w in terms if w not in STOP and len(w) >= 3)
    aliases = [w for w, n in counts.most_common(6) if n >= 2 and w not in title.lower() and len(w) <= 60]
    for phrase in re.findall(r"\(([^()\n]{2,60})\)", title):
        if phrase not in aliases:
            aliases.insert(0, phrase)
    return dict(topic=topic, difficulty=level, aliases=aliases[:4],
                intents=[k for k, words in CUES.items() if score(v, words)])


def lessons(policy, title, body, concept, **explicit):
    profile = policy.profile
    domain = explicit.get("domain") or (profile.domain if profile else "chess")
    lang = explicit.get("language") or language(title+" "+body, profile.language if profile else "en")
    if profile and not policy.infer_metadata:
        lang = profile.language
        explicit.update(topic=profile.topic, difficulty=profile.difficulty)
    for i, part in enumerate(passages(body), 1):
        key = concept if i == 1 else f"{concept}.p{i}"
        caption = title if i == 1 else title[:286]+f" ({i})"
        meta = suggest(caption, part, profile.topic if profile else "strategy",
                       profile.difficulty if profile else "beginner")
        for k in ("topic", "difficulty"):
            if explicit.get(k):
                meta[k] = explicit[k]
        if profile and profile.aliases:
            meta["aliases"] = profile.aliases
        yield dict(source_id=policy.source_id, document_id=f"{key}.{lang}", concept_id=key,
                   domain=domain, language=lang, title=caption, revision=1, text=part, **meta)


def sections(text, profile):
    heading = re.compile(r"^(?:#{1,3}\s+(.+)|((?:chapter|lesson|chương|bài|phần|part)\s+[\divxlc]+(?:\b.*)?))$", re.I)
    title, lines, index = profile.title, [], 0
    for raw in chain(text.splitlines(), ["# END"]):
        line = raw.strip()
        match = heading.match(line) if len(line) <= 300 else None
        if not match:
            lines.append(line)
            continue
        body = "\n".join(lines).strip()
        if body:
            index += 1
            key = profile.concept_id if index == 1 else f"{profile.concept_id}.s{index}"
            yield title, body, key
        title = (match[1] or match[2]).strip()
        lines = []
    if not index:
        raise ValueError("empty_input")
