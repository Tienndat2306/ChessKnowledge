"""End-to-end private API checks on temporary data. No credentials, prompts or text in reports."""
import json
import os
from pathlib import Path
import sys
import time

from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from senseiknowledge.api import create_app
from senseiknowledge.contracts import Lookup, Result
from senseiknowledge.retrieval.evidence import preview
from senseiknowledge.settings import database_url

from ..sk066.corpus import build, expand, lookup
from ..sk066.score import read, require, timing
from ..sk066.study import POLICY, digest, questions

ROOT = Path(__file__).resolve().parent
PROTOCOL = json.loads((ROOT / "protocol.json").read_text("utf8"))


def cases():
    yield from (q for q in questions() if q["split"] != "dev")
    for name, code, en, vi in PROTOCOL["pairs"]:
        target = "lichess.puzzle." + code.encode().hex() if code else None
        for lang, query in (("en", en), ("vi", vi)):
            yield dict(id=name + "-" + lang, target=target, split="extra", query=query,
                       lang=lang, address="em" if lang == "vi" else "you", answer=False)


def measure(conn, candidate, group, catalog, live):
    def search(_, req):
        hits = lookup(conn, req, candidate)
        return Result(schema_version="1.0", request_id=req.request_id, strategy="lexical",
                      release_id=POLICY["release"] if candidate is None else "study",
                      hits=hits, status="ok" if hits else "no_match")

    result = {}
    for _ in range(3):
        with TestClient(create_app(searcher=search)) as client:
            for q in group:
                key, lang = q["id"], q["lang"]
                request = Lookup(request_id="sk067-" + key, domain="chess", query=q["query"],
                                 language=lang, top_k=3)
                start = time.perf_counter()
                response = client.post("/v1/retrieve", json=request.model_dump(),
                                       headers={"Authorization": "Bearer " + os.environ["SK_READ_TOKEN"]})
                actual = Result.model_validate(response.raise_for_status().json())
                actual.check_request(request)
                hits = actual.hits
                view = preview(request, hits, q["address"] if lang == "vi" else "em")
                elapsed = round((time.perf_counter() - start) * 1000, 3)
                for h in hits:
                    k = h.concept_id, lang
                    require(h == catalog[k] and (candidate is not None or k in live), "Hit mismatch")
                require(view["language"] == lang and q["address"] in view["message"].rstrip(".").split(),
                        "Wrong language or address")
                cited = view["citation"]
                if cited:
                    first = hits[0]
                    require(view["status"] == "excerpt" and view["excerpt"] == first.text
                            and "[1]" in view["message"]
                            and cited == first.model_dump(include={"chunk_id", "concept_id", "title",
                                                                  "attribution", "revision", "source_id"}),
                            "Citation mismatch")
                else:
                    require("[1]" not in view["message"] and "excerpt" not in view, "False source")
                row = dict(ids=[h.concept_id for h in hits], preview=view["status"],
                           citation=cited["chunk_id"] if cited else None)
                prev = result.setdefault(key, dict(**row, ms=[]))
                require(all(prev[k] == v for k, v in row.items()), "Unstable ranking")
                prev["ms"].append(elapsed)
    return result


def summarize(rows, group):
    positives = [q for q in group if q["target"]]
    gaps = [q for q in group if not q["target"]]
    def correct(q, n):
        return q["target"] in rows[q["id"]]["ids"][:n]
    cited = [q for q in group if rows[q["id"]]["citation"]]
    times = [t for q in group for t in rows[q["id"]]["ms"]]
    top1 = sum(correct(q, 1) for q in positives)
    top3 = sum(correct(q, 3) for q in positives)
    refused = sum(not rows[q["id"]]["ids"] for q in gaps)
    wrong = sum(not correct(q, 1) for q in cited)
    for q in group:
        row = rows[q["id"]]
        require(len(row["ms"]) == 3, "Missing repeat")
        require(len(set(row["ids"])) == len(row["ids"]) <= 3, "Invalid ranking")
        require(bool(row["citation"]) == (row["preview"] == "excerpt"), "Invalid citation status")
        if row["citation"]:
            require(row["ids"] and row["citation"].startswith(
                f'{row["ids"][0]}.{q["lang"]}.r'), "Wrong citation scope")
    latency = timing(times)
    gates = PROTOCOL["gates"]
    failed = []
    for metric, value in (("top1", top1 / len(positives)), ("recall3", top3 / len(positives)),
                          ("gap", refused / len(gaps) if gaps else 1)):
        if value < gates[metric]:
            failed.append(metric)
    if wrong > gates["wrong_citation"]:
        failed.append("wrong_citation")
    if latency["p95_ms"] > gates["p95_ms"]:
        failed.append("p95_ms")
    return dict(positives=len(positives), top1=top1, top3=top3, gaps=len(gaps), refused=refused,
                excerpts=len(cited), wrong_citation=wrong, latency=latency, failed=failed)


def main():
    raw = sys.stdin.buffer.read()
    require(digest(raw) == POLICY["snapshot"], "Snapshot drift")
    snapshot = json.loads(raw)
    groups = {s: [q for q in cases() if q["split"] == s] for s in ("test", "lookup", "extra")}
    games = {r["payload"]["concept_id"]: r["game"] for r in snapshot["rows"] if r["game"]}
    extras = {games[q["target"]] for q in groups["extra"] if q["target"]}
    require(len(extras) == 4 and extras.isdisjoint(games.get(q["target"]) for q in questions()),
            "Game leakage")
    data = dict(snapshot=digest(raw), protocol=PROTOCOL["id"],
                protocol_digest=digest((ROOT / "protocol.json").read_text("utf8").encode()))
    with create_engine(database_url()).connect() as conn:
        catalog, live, _ = build(conn, snapshot)
        require(snapshot["active"] == POLICY["release"], "Release mismatch")
        require(all((q["target"], q["lang"]) in catalog for q in cases() if q["target"]),
                "Unknown expected lesson")
        for name in ("active", "trial"):
            candidate = None if name == "active" else expand(conn)
            rows = {}
            for group in groups.values():
                rows.update(measure(conn, candidate, group, catalog, live))
            cohorts = dict(groups, answers=[q for q in groups["test"] if q["answer"]])
            for lang in ("en", "vi"):
                cohorts[lang] = [q for q in groups["test"] if q["lang"] == lang]
            data[name] = dict(rows=rows, summary={s: summarize(rows, qs) for s, qs in cohorts.items()})
    old, _ = read()
    data["baseline"] = {q["id"]: old["rows"][q["id"]]["lexical"]["ids"]
                        for q in groups["test"]}
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
