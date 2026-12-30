"""End-to-end, disposable SK-05 CLI and API acceptance. No external website or active database."""
import argparse
from itertools import islice
import json
from pathlib import Path
import tempfile
from uuid import uuid4

import chess
import httpx

from verify_sk01 import ROOT, verify


def games(board, plies):
    if not plies:
        yield dict(kind="game", moves_uci=[m.uci() for m in board.move_stack], result=board.result())
        return
    for move in board.legal_moves:
        board.push(move)
        yield from games(board, plies-1)
        board.pop()


def fixture(folder):
    (folder/"inbox").mkdir()
    source = "sk05.disposable"
    policy = dict(source_id=source, locator="inbox/mixed.jsonl", owner="Synthetic",
                  attribution="Temporary acceptance only", storage=True, display=True,
                  format="jsonl", evidence="isolated simulation")
    (folder/"source.json").write_text(json.dumps(policy), encoding="utf8")
    with (folder/"inbox/mixed.jsonl").open("w", encoding="utf8", newline="\n") as stream:
        for row in islice(games(chess.Board(), 4), 10000):
            print(json.dumps(row), file=stream)
        print(json.dumps(row), file=stream)
        print("{bad row", file=stream)
        print(json.dumps(dict(kind="game", moves_uci=["e2e5"], result="*")), file=stream)
        for lang in ("en", "vi"):
            lesson = json.loads((ROOT/"fixtures/seed"/f"{lang}.json").read_text("utf8"))
            print(json.dumps(lesson | dict(source_id=source), ensure_ascii=False), file=stream)
    return source


def acceptance(folder, compose, port, token):
    source = fixture(folder)

    def worker(*args, answers=None):
        result = compose("run", "--rm", "-T", "--no-deps", "--pull", "never",
                         "knowledge-worker", "python", "-m", "senseiknowledge.cli", *args,
                         capture=True, answers=answers)
        if answers is None:
            return json.loads(result)

    def lookup(language, query):
        response = httpx.post(f"http://127.0.0.1:{port}/v1/retrieve", trust_env=False,
                              headers={"Authorization": "Bearer " + token},
                              json=dict(request_id=uuid4().hex, domain="chess", language=language, query=query))
        return response.raise_for_status().json()

    worker("register-source", "/data/source.json")
    args = ("collect", source, "--batch", "bulk", "--rows", "1000")
    paused = worker(*args, "--max-parts", "2")
    if paused["stage"] != "collecting" or paused["checkpoint"]["row"] != 2000:
        raise RuntimeError("Checkpoint not durable")
    (folder/"inbox/mixed.jsonl").unlink()  # only the generated fixture, never a user file
    job = worker(*args)
    if job["stage"] != "complete" or job["counts"] != dict(games=10000, lessons=2, rejected=2, duplicates=1):
        raise RuntimeError(f"Unexpected resume counts {job['counts']}")
    if job != worker("collection-status", "--batch", "bulk"):
        raise RuntimeError("Inconsistent manifest")
    stats = worker("game-stats", "--batch", "bulk")
    if stats["games"] != 10000 or stats["release_id"] != job["release_id"]:
        raise RuntimeError("Unexpected bulk aggregate")
    worker("validate", "--batch", "bulk")
    worker("review", "--batch", "bulk", answers="test-only\napprove\ntest\napprove\ntest\n")
    release = worker("publish", "--batch", "bulk")
    for lang, query in (("en", "Scholar's Mate"), ("vi", "bẫy khai cuộc")):
        result = lookup(lang, query)
        if result["release_id"] != release or result["hits"][0]["source_id"] != source:
            raise RuntimeError("Wrong lesson provenance")
    worker("revoke", source)
    if lookup("en", "Scholar's Mate")["status"] != "no_match" or any(p.is_file() for p in (folder/"sk05").rglob("*")):
        raise RuntimeError("Revoked material still accessible")
    print("SK-05 acceptance passed", job["counts"], release, stats["release_id"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cached", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="sk05-") as temporary:
        verify(temporary, cached=args.cached,
               corpus_check=lambda *params: acceptance(Path(temporary), *params))
