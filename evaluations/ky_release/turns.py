"""Observe the actual Ky HTTP handlers in a disposable ChessSensei container."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import time
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from app.coach import chat, knowledge
from app.main import app

BASE = "/api/coach/sessions"
KY = dict(mentor="sensei_ky", mode="ollama")
STUDY = Path(__file__).with_name("study.json")


def measure(arm):
    study = json.loads(STUDY.read_bytes())
    assert arm in study["arms"] and knowledge.enabled() == (arm != "off")
    assert os.environ["DATABASE_URL"] == "sqlite:////tmp/ky-evaluation.db"
    url = os.environ["SENSEI_KY_BASE_URL"]
    with httpx.Client(timeout=100, trust_env=False) as client:
        tags = client.get(url + "/api/tags").raise_for_status().json()
        model = next(m for m in tags["models"] if m["name"] == study["model"])
        assert model["digest"] == study["digest"]
        client.post(url + "/api/generate", json=dict(model=model["name"], prompt="",
                    stream=False, keep_alive="5m")).raise_for_status()

    raw_fetch = knowledge.fetch
    provider = chat.providers[chat.KY]
    raw_reply = provider.reply
    meta = {}
    hits = {}

    async def observe(query):
        start = time.perf_counter()
        meta["lookup"] = query.query
        try:
            result = await raw_fetch(query)
            assert result.release_id == study["release"]
            meta.update(release=result.release_id, strategy=result.strategy,
                        hits=[h.concept_id for h in result.hits])
            for hit in result.hits:
                assert hit.domain == query.domain and hit.language == query.language
                hits[hit.chunk_id] = hit
            return result
        finally:
            meta["lookup_ms"] = round((time.perf_counter() - start) * 1000, 2)

    async def generate(request):
        meta["facts"] = len(request.facts)
        try:
            return await raw_reply(request)
        except Exception as exc:
            meta["provider_error"] = type(exc).__name__
            raise

    knowledge.fetch = observe
    provider.reply = generate
    with TestClient(app) as c:
        assert c.get(BASE + "/ky/status").json()["state"] == "ready"
        paths, expected = {}, {}
        links = study.get("continue_from", {})
        for i, (family, target, address, en, vi, _) in enumerate(study["pairs"]):
            if i == 6:
                c.post("/api/auth/register", json=dict(username="StudyStudent",
                       password=secrets.token_hex(16))).raise_for_status()
            for lang, question in (("en", en), ("vi", vi)):
                key = family + "-" + lang
                meta.clear()
                hits.clear()
                data = dict(request_id=uuid4().hex, ui=lang, question=question)
                parent = links.get(key)
                if parent and parent[-2:] != lang:
                    # Keep the UI language unchanged so the message must drive the switch.
                    data["ui"] = parent[-2:]
                if i < 6:
                    path = BASE + "/preview"
                    data.update(KY)
                elif parent:
                    path = paths[parent]
                    assert expected[path][-1][0] == parent
                else:
                    created = c.post(BASE, json=KY)
                    if created.status_code == 429:
                        time.sleep(61)
                        created = c.post(BASE, json=KY)
                    sid = created.raise_for_status().json()["id"]
                    path = BASE + "/" + sid + "/messages"
                    assert path not in expected
                    expected[path] = []
                for _ in range(2):
                    start = time.perf_counter()
                    response = c.post(path, json=data)
                    ms = round((time.perf_counter() - start) * 1000, 2)
                    if response.status_code != 429:
                        break
                    time.sleep(61)
                answer = response.raise_for_status().json()
                refs = answer.get("citations", [])
                for ref in refs:
                    hit = hits[ref["chunk_id"]]
                    assert ref["release_id"] == study["release"]
                    assert (ref["revision"], ref["source_id"]) == (hit.revision, hit.source_id)
                    if hit.example:
                        assert ref["example"] == knowledge.replay(hit.example)
                assert arm != "off" or not meta.get("lookup")
                if i >= 6:
                    paths[key] = path
                    expected[path].append((key, question, answer["reply"], knowledge.references(refs)))
                    history = c.get(path).raise_for_status().json()["messages"]
                    assert [(m["question"], m["reply"], m.get("citations", [])) for m in history] == [
                        (q, reply, citations) for _, q, reply, citations in expected[path]]
                if links:
                    meta.update(previous=parent, ui=data["ui"], turn=len(expected[path]) if i >= 6 else 1)
                print(json.dumps(dict(id=key, arm=arm, path="guest" if i < 6 else "signed",
                    source=answer["source"], ms=ms, language=answer["language"],
                    reply=answer["reply"], refs=[ref["chunk_id"] for ref in refs],
                    study=hashlib.sha256(STUDY.read_text("utf8").encode()).hexdigest(), **meta),
                    ensure_ascii=False), flush=True)


if __name__ == "__main__":
    measure(sys.argv[1])
