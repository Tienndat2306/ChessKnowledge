"""Opt-in client regression. Run in the ChessSensei interpreter via verify_sk03.py."""
import asyncio
import os
import sys


async def check():
    sys.path.insert(0, "backend")
    from app.coach import knowledge

    for en, vi, expected in [
        ("How can I defend against Scholar’s Mate?", "Làm sao để chống Scholar’s Mate?",
         "opening.scholars_mate_defense"),
        ("What is a passed pawn?", "Tốt thông là gì?", "passed_pawn.definition"),
        ("Show me an example of a passed pawn.", "Thầy cho con ví dụ về tốt thông.", "passed_pawn.example"),
        ("How can I stop a passed pawn?", "Làm sao để ngăn tốt thông?", "passed_pawn.blockade"),
        ("How do I support a passed pawn?", "Làm sao để hỗ trợ tốt thông?", "passed_pawn.support"),
    ]:
        for language, question in (("en", en), ("vi", vi)):
            subject = knowledge.topic(question, language)
            result = await knowledge.retrieve(subject, language)
            if result is None:
                raise RuntimeError("Ky did not receive a valid v1 response")
            hit, = result.hits
            facts = knowledge.facts_for(result, question)
            if hit.concept_id != "chess." + expected or facts != ((hit.chunk_id, hit.text),):
                raise RuntimeError("Incorrect lesson or evidence too large for Ky")
            citation, = knowledge.citations(result, [hit.chunk_id], facts)
            if not citation["example"]["moves_san"]:
                raise RuntimeError("Missing replay in Ky citation")
    print("SK-04.1C Ky adapter and replay checks passed")


if __name__ == "__main__":
    if os.getenv("SK03_DISPOSABLE") != "1":
        raise SystemExit("Use scripts/verify_sk03.py with a disposable knowledge service")
    asyncio.run(check())
