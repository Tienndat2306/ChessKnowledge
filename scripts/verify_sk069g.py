"""Verify the private Academy surface and one real citation per language."""
from pathlib import Path
from uuid import uuid4
import json
import subprocess
from urllib.request import build_opener, ProxyHandler, Request

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8081/api"
KY = BASE + "/coach/sessions"
HTTP = build_opener(ProxyHandler({}))


def inspect(service):
    return json.loads(subprocess.check_output(["docker", "inspect", "sk069g-" + service + "-1"]))[0]


def check_private():
    services = {s: inspect(s) for s in ("frontend", "backend", "ollama", "db", "knowledge-api")}
    for service, data in services.items():
        assert data["State"]["Running"], service
        ports = data["HostConfig"]["PortBindings"]
        if service == "frontend":
            assert ports == {"80/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8081"}]}
        else:
            assert not ports, service
        env = dict(e.split("=", 1) for e in data["Config"]["Env"])
        if service not in ("knowledge-api", "backend"):
            assert not {"SK_READ_TOKEN", "SENSEI_KNOWLEDGE_TOKEN"}.intersection(env)
        if service != "knowledge-api":
            assert "SK_DB_PASSWORD" not in env
        if service == "backend":
            assert env["SENSEI_KNOWLEDGE_ENABLED"] == "1" and not env.get("SENSEI_LINH_API_KEY")
        if service == "knowledge-api":
            assert env["SK_SEARCH_MODE"] == "lexical"
            assert "default_transaction_read_only=on" in env["PGOPTIONS"]
    assert any(m.get("Name") == "sk069g_chessdata" for m in services["db"]["Mounts"])
    assert any(m.get("Name") == "chesssensei_ky_models" and not m["RW"]
               for m in services["ollama"]["Mounts"])
    net = json.loads(subprocess.check_output(["docker", "network", "inspect", "sk069g_retrieval"]))[0]
    assert net["Internal"] and set(net["Containers"]) == {services[k]["Id"] for k in ("knowledge-api", "backend")}


def ask(lang, question):
    body = dict(mentor="sensei_ky", mode="ollama", request_id=uuid4().hex, ui=lang, question=question)
    req = Request(KY + "/preview", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with HTTP.open(req, timeout=50) as reply:
        return json.load(reply)


def main():
    check_private()
    with HTTP.open(KY + "/ky/status", timeout=10) as reply:
        assert json.load(reply)["state"] == "ready"
    release = json.loads((ROOT / "docs/SK069E-snapshot.json").read_bytes())["release"]
    for lang, question in [("vi", "Thầy giải thích cho em bài Lichess 000Zo nhé."),
                           ("en", "Explain Lichess 000Zo.")]:
        answer = ask(lang, question)
        assert answer["source"] == "ollama" and answer["language"] == lang
        ref, = answer["citations"]
        assert ref["release_id"] == release
        assert ref["chunk_id"] == f"lichess.puzzle.3030305a6f.{lang}.r4.c01"
        assert ref["example"]["moves_san"] == ["Re1+", "Kf2", "Rf1#"]
        print(lang, ref["chunk_id"], release)
    absent = ask("en", "Explain Lichess 000zo.")
    assert absent["source"] == "fallback" and not absent.get("citations")
    print("Passed privacy, citation, legal variation and missing-ID checks.")


if __name__ == "__main__":
    main()
