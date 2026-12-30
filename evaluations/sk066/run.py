"""Measure retrieval and short answers. Run via scripts/verify_sk066.py."""
import json
import os
from pathlib import Path
import sys
import time

import httpx
from sqlalchemy import create_engine

from senseiknowledge.contracts import Lookup
from senseiknowledge.settings import database_url

from ..hybrid import fuse
from .corpus import Vectors, build, expand, lookup
from .study import ARMS, POLICY, calibrate, digest, inputs, questions

OUT = Path("/out")


def elapsed(start):
    return round((time.perf_counter() - start) * 1000, 3)


def save(name, data):
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf8")


def retrieve(conn, cases, snapshot):
    hits, live, groups = build(conn, snapshot)
    print("Indexed", len(hits), "editions")
    vectors = Vectors(groups)
    dev = [(q, vectors.search(q)) for q in cases if q["split"] == "dev"]
    calibration = calibrate(dev)
    print("Vector threshold", calibration["cutoff"])
    rows = {q["id"]: {} for q in cases}
    candidate = None
    for arm in POLICY["arms"]:
        if arm == "lexical":
            candidate = expand(conn)
        for q in cases:
            req = Lookup(request_id="sk066-request", domain="chess", language=q["lang"],
                         query=q["query"], top_k=POLICY["top_k"])
            times, result = [], None
            for _ in range(POLICY["repeats"]):
                start = time.perf_counter()
                selected = [] if arm == "off" else lookup(conn, req, candidate)
                if arm == "hybrid":
                    semantic = [hits[key, q["lang"]] for key, score in vectors.search(q)
                                if score >= calibration["cutoff"]]
                    selected = fuse(selected, semantic, req.top_k, POLICY["rrf_k"])
                times.append(elapsed(start))
                if result is not None and result != selected:
                    raise ValueError("Unstable ranking")
                result = selected
            for h in result:
                key = h.concept_id, q["lang"]
                if hits[key] != h or (arm == "active" and key not in live):
                    raise ValueError("Scope, provenance or example mismatch")
            rows[q["id"]][arm] = dict(ms=times, ids=[h.concept_id for h in result])
    catalog = {lang: {key: dict(chunk=h.chunk_id, source=h.source_id, example=bool(h.example),
                                live=(key, lang) in live)
                      for (key, language), h in hits.items() if language == lang}
               for lang in ("en", "vi")}
    return hits, dict(calibration=calibration, rows=rows, catalog=catalog)


def generate(client, q, arm, context):
    start = time.perf_counter()
    if arm != "off" and context is None:
        answer = ("I don't have a source to answer you." if q["lang"] == "en"
                  else f"Thầy chưa có nguồn để trả lời {q['address']}.")
        mode = "fallback"
    else:
        language = "English" if q["lang"] == "en" else "Vietnamese (refer to yourself as thầy)"
        system = (f"You are a chess tutor. Respond in {language} in at most two sentences. "
                  f"Address the student directly as '{q['address']}'. ")
        if context:
            system += ("Use only reference [1]. Cite [1] after your answer. "
                       "If the reference cannot answer the question, say you lack evidence.")
            prompt = f"[1] {context.title}\n{context.text}\n\n{q['query']}"
        else:
            system += "Use your knowledge. If unsure say you lack evidence."
            prompt = q["query"]
        response = client.post("/api/generate", json=dict(
            model=POLICY["model"], options=POLICY["options"], stream=False,
            system=system, prompt=prompt))
        response.raise_for_status()
        body = response.json()
        if not body.get("done"):
            raise ValueError("Incomplete generation")
        answer = body["response"].strip()
        mode = body.get("done_reason", "generated")
    return answer, dict(ms=elapsed(start), mode=mode, sha256=digest(answer.encode()))


def main():
    raw = sys.stdin.buffer.read()
    snapshot = json.loads(raw)
    if digest(raw) != POLICY["snapshot"] or snapshot["active"] != POLICY["release"]:
        raise ValueError("Changed snapshot")
    cases = list(questions())
    with create_engine(database_url()).connect() as conn:
        hits, data = retrieve(conn, cases, snapshot)
    data.update(inputs=inputs(), image=os.environ["SK_EVAL_IMAGE"], answers={})
    save("measurements.json", data)
    answers = {}
    with httpx.Client(base_url="http://127.0.0.1:11434", trust_env=False,
                      timeout=POLICY["gates"]["answer_budget_ms"] / 1000) as client:
        data["ollama"] = client.get("/api/version").raise_for_status().json()["version"]
        for q in cases:
            if not q["answer"]:
                continue
            for arm in ARMS:
                key = q["id"] + "/" + arm
                ids = data["rows"][q["id"]][arm]["ids"]
                context = hits[ids[0], q["lang"]] if ids else None
                answers[key], data["answers"][key] = generate(client, q, arm, context)
            print(q["id"], len(answers))
            save("answers.json", answers)
            save("measurements.json", data)


if __name__ == "__main__":
    main()
