"""Exercise the entire CLI and live API with simulated approvals in a disposable DB."""
import argparse
import json
import tempfile
from uuid import uuid4

import httpx

from verify_sk01 import ROOT, verify


def foundations_check(worker, lookup):
    """Simulate the review queue only inside the disposable verification project."""
    batch = "foundations-v1"
    imported = worker("ingest", "fixtures/foundations")
    if len(imported) != 10 or imported != worker("ingest", "fixtures/foundations"):
        raise RuntimeError("Unexpected foundations batch")
    worker("grant", "original.foundations", "--evidence", "isolated-test-only")
    checked = worker("validate", "--batch", batch)
    if set(checked) != set(imported) or set(checked.values()) != {"validated"}:
        raise RuntimeError("Unvalidated foundations lesson")
    worker("review", "--batch", batch, answers="test-only\n" + "approve\ntest\n" * 10)
    release = worker("publish", "--batch", batch)
    for en, vi, expected in [
        ("Scholar's Mate defense", "chiếu hết bốn nước phòng thủ", "opening.scholars_mate_defense"),
        ("passed pawn definition", "tốt thông định nghĩa", "passed_pawn.definition"),
        ("passed pawn explanation", "tốt thông giải thích", "passed_pawn.definition"),
        ("passed pawn example", "tốt thông ví dụ", "passed_pawn.example"),
        ("passed pawn defense", "tốt thông phòng thủ", "passed_pawn.blockade"),
        ("passed pawn strategy", "tốt thông chiến thuật", "passed_pawn.support"),
    ]:
        for language, query in (("en", en), ("vi", vi)):
            result = lookup(language, query)
            hit, = result["hits"]
            if (result["release_id"] != release or hit["language"] != language
                    or hit["concept_id"] != "chess." + expected or hit["example"]["claim"] != "legal"):
                raise RuntimeError("Mismatched foundations evidence")
    print("SK-04.1C bilingual corpus checks passed", release, flush=True)


def corpus_check(compose, port, token, *, bridge=None):
    def worker(*args, answers=None):
        result = compose("run", "--rm", "-T", "--no-deps", "--pull", "never",
                         "knowledge-worker", "python", "-m", "senseiknowledge.cli", *args,
                         capture=True, answers=answers)
        if answers is None:
            return json.loads(result)

    def lookup(language, query=None):
        if query is None:
            query = "bẫy khai cuộc" if language == "vi" else "Scholar's Mate"
        response = client.post("/v1/retrieve", json=dict(request_id=uuid4().hex,
                               domain="chess", language=language, query=query))
        response.raise_for_status()
        return response.json()

    expected = json.loads((ROOT / "contracts/v1/ok.json").read_text(encoding="utf-8"))
    ids = worker("ingest", "fixtures/seed")
    if ids != worker("ingest", "fixtures/seed"):
        raise RuntimeError("Unstable import")
    worker("grant", "original.openings", "--evidence", "isolated-test-only")
    worker("validate", "--batch", "seed")
    worker("review", "--batch", "seed", answers="test-only\napprove\ntest\napprove\ntest\n")
    release = worker("publish", "--batch", "seed")
    worker("ingest", "fixtures/seed")
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=5, trust_env=False,
                      headers={"Authorization": f"Bearer {token}"}) as client:
        client.get("/health/ready").raise_for_status()
        vi = lookup("vi")
        if vi != expected | {"request_id": vi["request_id"], "release_id": release}:
            raise RuntimeError("Unexpected Vietnamese evidence")
        if lookup("en")["hits"][0]["language"] != "en":
            raise RuntimeError("Unexpected English evidence")
        for language, subject, explanation, defense in [
            ("en", "Scholar's Mate", "explanation", "defense"),
            ("vi", "chiếu hết bốn nước", "giải thích", "phòng thủ"),
        ]:
            lesson = lookup(language, f"{subject} {explanation}")
            gap = lookup(language, f"{subject} {defense}")
            if (lesson["hits"] != lookup(language)["hits"] or gap["status"] != "no_match"
                    or gap["hits"] or gap["release_id"] != release):
                raise RuntimeError("Opening example crossed the defensive evidence boundary")
        print("SK-04.1B bilingual intent checks passed", release, flush=True)
        foundations_check(worker, lookup)
        if bridge:
            bridge(port, token)
        worker("rollback", release)
        if lookup("en", "Scholar's Mate defense")["status"] != "no_match":
            raise RuntimeError("Rollback retained evidence from the later release")
        worker("withdraw", "chess.opening.scholars_mate.vi", "1", "--reason", "test")
        if lookup("vi")["hits"] or not lookup("en")["hits"]:
            raise RuntimeError("Withdrawal did not isolate the selected revision")
        worker("revoke", "original.openings")
        if lookup("en")["status"] != "no_match":
            raise RuntimeError("Revoked source still visible")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cached", action="store_true")
    with tempfile.TemporaryDirectory(prefix="sk02-") as directory:
        verify(directory, cached=parser.parse_args().cached, corpus_check=corpus_check)
    print("SK-02 acceptance checks passed")
