import re
import unicodedata

CONFIG = {"version": 2, "parser": "simple", "min_terms": 3,
          "ranking": ["intent", "title", "alias", "ts_rank_cd", "chunk_id"],
          "legacy_intents": ["definition", "explanation"]}
TOPICS = {"opening_traps": ["opening traps", "opening trap", "bẫy nhập cuộc", "bẫy khai cuộc"]}


def fold(value: str) -> str:
    normalized = unicodedata.normalize("NFD", value.casefold().replace("đ", "d"))
    normalized = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return " ".join(re.findall(r"[a-z0-9]+", normalized))


def passages(body: str):
    """Keep paragraph boundaries where possible, with a hard excerpt limit."""
    while len(body) > 1200:
        cut = next((pos for sep in ("\n", ". ", " ")
                    if (pos := body.rfind(sep, 600, 1200)) >= 0), -1)
        cut = cut + 1 if cut >= 0 else 1200
        yield body[:cut].strip()
        body = body[cut:].lstrip()
    if body.strip():
        yield body.strip()


def chunks(lesson):
    aliases = sorted(set(lesson.aliases + TOPICS.get(lesson.topic, [])))
    keywords = sorted({fold(value) for value in [lesson.title, *aliases]} - {""})
    for ordinal, body in enumerate(passages(lesson.text), 1):
        if lesson.intents and ordinal > 1:
            raise ValueError("keep_intents_in_one_excerpt")
        if lesson.example and ordinal > 1:
            raise ValueError("keep_example_in_one_excerpt")
        yield dict(chunk_id=f"{lesson.document_id}.r{lesson.revision}.c{ordinal:02}",
                   ordinal=ordinal, body=body, aliases=aliases, keywords=keywords,
                   names=" ".join(keywords), folded=fold(body), tokens=len(body.split()))
