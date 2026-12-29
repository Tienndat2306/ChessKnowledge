"""Exercise the entire CLI and live API with simulated approvals in a disposable DB."""
import argparse
import json
import tempfile
from uuid import uuid4

import httpx

from verify_sk01 import ROOT, verify


def corpus_check(compose, port, token, *, bridge=None):
    def worker(*args, answers=None):
        result = compose("run", "--rm", "-T", "--no-deps", "--pull", "never",
                         "knowledge-worker", "python", "-m", "senseiknowledge.cli", *args,
                         capture=True, answers=answers)
        if answers is None:
            return json.loads(result)

    def lookup(language):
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
    if bridge:
        bridge(port, token)
    worker("ingest", "fixtures/seed")
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=5, trust_env=False,
                      headers={"Authorization": f"Bearer {token}"}) as client:
        client.get("/health/ready").raise_for_status()
        vi = lookup("vi")
        if vi != expected | {"request_id": vi["request_id"], "release_id": release}:
            raise RuntimeError("Unexpected Vietnamese evidence")
        if lookup("en")["hits"][0]["language"] != "en":
            raise RuntimeError("Unexpected English evidence")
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
