"""Extract a reviewer preview from the current ranked hits only. No generated chess claims."""
import re

from senseiknowledge.indexing import fold
from senseiknowledge.contracts import Hit, Lookup
from senseiknowledge.retrieval.query import parameters
from senseiknowledge.validation import replay


# The reviewer can focus on a complete paragraph without changing the v1
# citation, the stored chunk or the exact evidence available to other clients.
CONDITION = re.compile(r"\b(if|unless|except|provided|must|only|never|beware|"
                       r"neu|tru khi|ngoai tru|chi khi|phai|duy nhat|khong bao gio|luu y)\b")


def focus(plan, hit: Hit) -> str:
    body = hit.text
    if plan["puzzle"]:
        solution, side, takeaway = (("Solution · ", "Alternative · ", "Takeaway · ")
                                   if hit.language == "en" else ("Lời giải · ", "Biến khác · ", "Ghi nhớ · "))
        start = body.find("\n\n" + solution)
        if start < 0:
            return body
        main = body[start + 2:].split("\n\n" + takeaway, 1)[0]
        line, sep, alternative = main.partition("\n\n" + side)
        if plan["alternative"]:
            return side + alternative if sep and alternative.strip() else body
        return line
    if plan["theory"] and "\n\n" in body:
        first, rest = body.split("\n\n", 1)
        if (any(" " + name + " " in " " + fold(first) + " " for name in plan["labels"])
                and not CONDITION.search(fold(rest))):
            return first
    return body


def preview(request: Lookup, hits: list[Hit], address: str = "em") -> dict:
    en = request.language == "en"
    if address not in ("em", "con"):
        raise ValueError("Invalid Vietnamese address")
    fallback = ("I don't have enough evidence to answer you." if en
                else f"Thầy chưa có đủ tài liệu để trả lời {address}.")

    def decline(reason):
        return dict(status=reason, language=request.language, message=fallback, citation=None)

    plan = parameters(request.query)
    if not plan["allowed"]:
        return decline("unsupported")
    if not hits:
        return decline("no_match")
    hit = hits[0]
    if plan["puzzle"] and hit.concept_id != plan["puzzle_concept"]:
        return decline("invalid")
    if (hit.domain != "chess" or request.domain != hit.domain or request.language != hit.language
            or not all(s.strip() for s in (hit.attribution, hit.text, hit.title, hit.source_id))
            or not hit.chunk_id.startswith(f"{hit.concept_id}.{hit.language}.r{hit.revision}.c")):
        return decline("invalid")
    # Broad term overlap alone is insufficient for an answer. The SQL ranker already
    # requires the full subject alias or all requested squares in the same passage.
    exact_title = hit.title.casefold() in (t.casefold() for t in plan["titles"])
    if not plan["named"] and not exact_title and not plan["puzzle"]:
        if len(plan["squares"]) < 2 or len(hits) > 1:
            return decline("ambiguous")
    elif len(hits) > 1 and not exact_title:
        return decline("ambiguous")
    if hit.example is not None:
        try:
            replay(hit.example)
        except ValueError:
            return decline("invalid")
    elif plan["squares"] or plan["intent"] == "example":
        return decline("invalid")
    lead = ("Here is the lesson excerpt for you [1]." if en
            else f"Thầy trích đoạn sau để {address} tham khảo [1].")
    return dict(status="excerpt", language=request.language, message=lead, excerpt=hit.text,
                focus=focus(plan, hit),
                citation=hit.model_dump(include={"source_id", "chunk_id", "revision", "title",
                                                 "attribution", "concept_id"}))
