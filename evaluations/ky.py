"""Measure synthetic turns through the real ChessSensei provider, without account state."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import httpx

HERE = Path(__file__).resolve().parent


async def run(chess, arm, destination):
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    os.environ["DATABASE_URL"] = "sqlite:///:memory:"
    os.environ["SENSEI_KNOWLEDGE_ENABLED"] = "0" if arm == "off" else "1"
    sys.path.insert(0, str(chess / "backend"))
    from app.coach import chat, knowledge
    from app.coach.context import Preferences, resolve
    from app.coach.ky import MasterKy

    protocol = json.loads((HERE / "protocol.json").read_text("utf8"))
    cases = json.loads((HERE / "questions.json").read_text("utf8"))
    provider = MasterKy()
    chat.providers[chat.KY] = provider
    os.environ["SENSEI_KY_MODEL"] = protocol["ky_model"]
    url = os.environ["SENSEI_KY_BASE_URL"]
    async with httpx.AsyncClient(timeout=90, trust_env=False) as client:
        tags = (await client.get(url + "/api/tags")).raise_for_status().json()
        digest = next(m["digest"] for m in tags["models"] if m["name"] == protocol["ky_model"])
        if not digest.startswith(protocol["ky_digest_prefix"]):
            raise ValueError("Wrong generation model")
        # Load once per arm, outside turn timing. No learner data.
        (await client.post(url + "/api/generate", json=dict(model=protocol["ky_model"],
                           prompt="", stream=False, keep_alive="10m"))).raise_for_status()

    fetch = knowledge.fetch
    evidence = {}

    async def observed(query):
        result = await fetch(query)
        evidence.update(strategy=result.strategy, hits=[h.concept_id for h in result.hits])
        return result

    knowledge.fetch = observed
    with destination.open("x", encoding="utf8") as out:
        for case in cases:
            if not case["ky"]:
                continue
            evidence.clear()
            t0 = time.perf_counter()
            thread = resolve(None, case["question"], case["language"], Preferences())
            answer, source, refs = await chat.respond(chat.KY, "ollama", thread, case["question"], ())
            elapsed = round(1000 * (time.perf_counter() - t0), 2)
            record = dict(id=case["id"], arm=arm, model=digest, source=source, ms=elapsed,
                          hash=hashlib.sha256(answer.encode()).hexdigest(), answer=answer,
                          language=thread.language, address=thread.learner if thread.language=="vi" else "you",
                          citations=[r["chunk_id"] for r in refs], **evidence)
            print(json.dumps(record, ensure_ascii=False), file=out, flush=True)
            print(arm, case["id"], source, elapsed, flush=True)


if __name__ == "__main__":
    asyncio.run(run(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])))
