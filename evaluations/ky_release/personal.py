"""Switch the existing local ChessSensei installation to the approved 106-pair build."""
import argparse
import json
from pathlib import Path
import re
import secrets
from hashlib import sha256
from urllib.request import build_opener, ProxyHandler, Request
from uuid import uuid4

from .heldout import ROOT
from .rehearsal import docker
from .score import check
from .sk069n_backup import (PINS, dump, fingerprint, restore, restored, sql,
                             verified_dump, verify_release)

GAME = Path("D:/Game/ChessSensei")
PRIVATE = GAME / ".env.sk069o"
CONF = PRIVATE / "compose.yaml"
TEMPLATE = ROOT / "integrations/chesssensei/compose.personal.yaml"
BEFORE = ROOT / "data/sk069o/before"
PLAN = json.loads((ROOT / "docs/SK069O-personal.json").read_bytes())
RELEASE = PLAN["release"]
BASE = b"COMPOSE_FILE=compose.yaml;compose.ky.yaml"
ACTIVE = BASE + b";.env.sk069o/compose.yaml"
STORE = "chesssensei-knowledge-db-1"
DB = "chesssensei-db-1"
BACKEND = "chesssensei-backend-1"
API = "chesssensei-senseiknowledge-api-1"
CORPUS = "senseiknowledge"
URL = "http://127.0.0.1:8080"
HTTP = build_opener(ProxyHandler({}))
TAGS = {"backend": "chesssensei-backend:sk069o", "frontend": "chesssensei-frontend:sk069o",
        "knowledge": "senseiknowledge:sk069o"}


def compose(*args, overlay=False):
    files = ["-f", "compose.yaml", "-f", "compose.ky.yaml", "-f", str(CONF)] if overlay else []
    return docker("compose", "-p", "chesssensei", *files, *args, cwd=GAME, timeout=240)


def state():
    return json.loads((BEFORE / "state.json").read_bytes())


def info(name):
    return json.loads(docker("inspect", name))[0]


def check_config(config):
    services = config["services"]
    check(set(services) == {"frontend","backend","db","ollama","senseiknowledge-api","knowledge-db"},
          "Unexpected ChessSensei services")
    for key, service in services.items():
        ports = service.get("ports", [])
        if key in ("frontend", "db"):
            check(len(ports) == 1 and ports[0]["host_ip"] == "127.0.0.1", "Non-local bind")
            if key == "frontend":
                check(str(ports[0]["published"]) == "8080", "Wrong frontend")
        else:
            check(not ports, "Service exposed")
        if key in ("frontend", "backend", "senseiknowledge-api"):
            tag = TAGS["knowledge" if key == "senseiknowledge-api" else key]
            check(service["image"] == tag and not service.get("build"), "Unpinned app")
    check(config["networks"]["retrieval"]["internal"] and config["networks"]["corpus"]["internal"],
          "Knowledge networks must be internal")
    for net, names in (("retrieval", {"backend", "senseiknowledge-api"}),
                       ("corpus", {"knowledge-db", "senseiknowledge-api"})):
        check({name for name, s in services.items() if net in s["networks"]} == names, "Network drift")
    env = services["backend"]["environment"]
    check(env["SENSEI_KNOWLEDGE_ENABLED"] == "1" and env["SENSEI_KY_BASE_URL"] == "http://ollama:11434"
          and env["SENSEI_KNOWLEDGE_TOKEN"] == services["senseiknowledge-api"]["environment"]["SK_READ_TOKEN"]
          and env["SENSEI_KNOWLEDGE_BASE_URL"] == "http://senseiknowledge-api:8091", "Bridge mismatch")
    for key in ("backend","frontend","db","ollama"):
        current = dict(e.split("=", 1) for e in info("chesssensei-" + key + "-1")["Config"]["Env"])
        for k,v in services[key].get("environment", {}).items():
            if not k.startswith("SENSEI_KNOWLEDGE_") and k != "SENSEI_KY_KEEP_WARM":
                check(current.get(k) == v, "Existing service settings differ for " + key)


def set_overlay(enabled):
    env = GAME / ".env"
    original = env.read_bytes()
    old, new = (BASE, ACTIVE) if enabled else (ACTIVE, BASE)
    lines = original.splitlines(keepends=True)
    matches = [i for i, line in enumerate(lines) if line.rstrip(b"\r\n") == old]
    check(len(matches) == 1, "Unexpected COMPOSE_FILE setting")
    idx = matches[0]
    lines[idx] = lines[idx].replace(old, new)
    tmp = PRIVATE / ("env-" + uuid4().hex)
    with tmp.open("xb") as out:
        out.write(b"".join(lines))
    check(env.read_bytes() == original, "Concurrent configuration change")
    tmp.replace(env)


def setup():
    check(PLAN["owner_authorized"] and not PLAN["public_deployment"] and PLAN["parent"] == PINS["release"]
          and re.fullmatch(r"lex-[0-9a-f]{32}", RELEASE), "Wrong deployment plan")
    check(BASE in (GAME / ".env").read_bytes().splitlines(), "Expected original launch settings")
    for name, tag in TAGS.items():
        prior = docker("image", "ls", "--no-trunc", "--format", "{{.ID}}", tag).decode().strip()
        if not prior:
            docker("tag", PLAN[name], tag)
        else:
            check(prior == PLAN[name], "Tag already points at another image")
    if not PRIVATE.exists():
        PRIVATE.mkdir()
        token = secrets.token_hex(32)
        (PRIVATE / "client.env").write_text("SENSEI_KNOWLEDGE_TOKEN=" + token + "\n")
        (PRIVATE / "database.env").write_text("POSTGRES_PASSWORD=" + secrets.token_hex(32) + "\n")
        (PRIVATE / "reader.env").write_text("SK_READ_TOKEN=" + token + "\nSK_DB_PASSWORD=" + secrets.token_hex(32) + "\n")
        CONF.write_bytes(TEMPLATE.read_bytes())
    check(CONF.read_bytes() == TEMPLATE.read_bytes(), "Overlay drift")
    config = json.loads(compose("config", "--format", "json", overlay=True))
    check_config(config)
    print("Local configuration checked", flush=True)
    compose("up", "-d", "--no-deps", "--no-build", "--pull", "never", "--wait", "knowledge-db", overlay=True)
    if sql(STORE, "SELECT count(*) FROM pg_tables WHERE schemaname='public'", db=CORPUS) == "0":
        restore(STORE, verified_dump("release"), db=CORPUS)
    if sql(STORE, "SELECT release_id FROM releases WHERE active", db=CORPUS) == PINS["release"]:
        verify_release(STORE, db=CORPUS)
        pw = config["services"]["senseiknowledge-api"]["environment"]["SK_DB_PASSWORD"]
        check(re.fullmatch("[0-9a-f]{64}", pw), "Invalid reader credential")
        sql(STORE, f"""
        BEGIN;
        INSERT INTO releases(release_id,search_config,manifest,published_at)
          SELECT '{RELEASE}',search_config,manifest || '{{"batch":"sk069o","scope":"personal_local_8080"}}'::jsonb,now()
          FROM releases WHERE active;
        INSERT INTO release_members SELECT '{RELEASE}',document_id,revision FROM release_members
          JOIN releases USING(release_id) WHERE active;
        UPDATE releases SET active=false WHERE active;
        UPDATE releases SET active=true WHERE release_id='{RELEASE}';
        CREATE ROLE ky_reader LOGIN PASSWORD '{pw}';
        ALTER ROLE ky_reader SET default_transaction_read_only=on;
        GRANT SELECT ON releases,release_members,chunks,revisions,documents,
                        examples,eligible_sources TO ky_reader;
        COMMIT;
        """, db=CORPUS)
    verify_release(STORE, db=CORPUS, release=RELEASE)
    check(sql(STORE, "SELECT has_table_privilege('ky_reader','revisions','SELECT'),"
              "has_table_privilege('ky_reader','revisions','UPDATE')", db=CORPUS) == "t|f", "Reader permissions")
    compose("up", "-d", "--no-deps", "--no-build", "--pull", "never", "--wait", "senseiknowledge-api", overlay=True)
    check(info(API)["Image"] == PLAN["knowledge"], "Wrong retrieval image")
    print("Private retrieval ready", RELEASE)


def health():
    with HTTP.open(URL + "/api/health", timeout=10) as response:
        check(json.load(response)["status"] == "ok", "ChessSensei not healthy")


def preview(question, lang, mode="ollama"):
    body = dict(mentor="sensei_ky", mode=mode, request_id=uuid4().hex, ui=lang, question=question)
    request = Request(URL + "/api/coach/sessions/preview", json.dumps(body).encode(),
                      {"Content-Type": "application/json"})
    with HTTP.open(request, timeout=65) as response:
        return json.load(response)


def verify():
    check_config(json.loads(compose("config", "--format", "json")))
    health()
    for service in ("frontend", "backend"):
        check(info(f"chesssensei-{service}-1")["Image"] == PLAN[service], "Unexpected app image")
    net = json.loads(docker("network", "inspect", "sensei-retrieval"))[0]
    check(net["Internal"] and {v["Name"] for v in net["Containers"].values()} == {BACKEND,API},
          "Unexpected retrieval network")
    for name in (STORE, API, BACKEND):
        check(not info(name)["HostConfig"]["PortBindings"], "Unexpected port")
    check(info("chesssensei-frontend-1")["HostConfig"]["PortBindings"] ==
          {"80/tcp": [{"HostIp":"127.0.0.1","HostPort":"8080"}]}, "Wrong bind address")
    for lang, question, chunk, terms in [
        ("vi", "Thầy cho em hỏi sau khi hậu ăn quân trong Lichess 003cs thì cần tính tiếp đòn phản công nào?",
         "lichess.puzzle.3030336373.vi.r4.c01", ("Qxe5", "Rc1+", "Kf2")),
        ("en", "Explain a rook skewer when the king is in front of the queen.",
         "chess.wiki.skewer.en.r1.c01", ("exposes the queen",)),
        ("en", "Can you explain the solution for the exact Lichess ID 003EP?", None, ("no reviewed lesson","003EP"))]:
        answer = preview(question, lang)
        check(answer["language"] == lang and all(t in answer["reply"] for t in terms), "Unexpected answer")
        if chunk:
            ref, = answer["citations"]
            check(answer["source"] == "ollama" and ref["chunk_id"] == chunk
                  and ref["release_id"] == RELEASE, "Citation mismatch")
            if chunk.startswith("chess.wiki"):
                check("CC BY-SA 4.0" in ref["attribution"] and "oldid=" in ref["attribution"], "Missing credit")
        else:
            check(answer["source"] == "fallback" and not answer.get("citations"), "Unexpected gap handling")
        print(lang, chunk or "declined missing ID", flush=True)
    local = preview("Explain the skewer.", "en", "local")
    check(local["source"] == "local" and not local.get("citations"), "Prepared mode changed")
    print("Personal RAG on 8080 verified. Prepared mode unchanged.")


def restart_apps():
    compose("up", "-d", "--no-deps", "--force-recreate", "--no-build", "--pull", "never",
            "--wait", "--wait-timeout", "130", "backend", "frontend")
    health()


def rollback():
    for service in ("frontend","backend"):
        tag = "chesssensei-" + service
        check(docker("image", "inspect", tag, "--format", "{{.Id}}").decode().strip()
              == state()["images"][service], "Original image tag has changed")
    set_overlay(False)
    restart_apps()
    check(not any(e.startswith("SENSEI_KNOWLEDGE_ENABLED=1") for e in info(BACKEND)["Config"]["Env"]),
          "Retrieval still enabled")
    compose("stop", "senseiknowledge-api", "knowledge-db", overlay=True)
    print("Original application restored. Database retained.")


def enable():
    baseline = state()
    check(CONF.read_bytes() == TEMPLATE.read_bytes(), "Overlay drift")
    check_config(json.loads(compose("config", "--format", "json", overlay=True)))
    for service, original in baseline["containers"].items():
        check(info("chesssensei-"+service+"-1")["Id"] == original, "Installation changed")
    for name in ("compose.yaml","compose.ky.yaml"):
        check((BEFORE/name).read_bytes() == (GAME/name).read_bytes(), "Base config changed")
    check(info(API)["State"]["Health"]["Status"] == "healthy", "Knowledge service unavailable")
    verify_release(STORE, db=CORPUS, release=RELEASE)
    check(sql(DB, "SELECT count(*) FROM games WHERE mode IN ('room','ranked') AND status='active'",
              "chess", "chesssensei") == "0", "Live match in progress")
    current = fingerprint(DB, "chess", "chesssensei")
    if current != baseline["database"]:
        path = BEFORE / ("chesssensei-" + uuid4().hex[:12] + ".dump")
        path.write_bytes(dump(DB, "chess", "chesssensei"))
        data = path.read_bytes()
        with restored(data) as clone:
            check(fingerprint(clone) == current == fingerprint(DB, "chess", "chesssensei"),
                  "Game data changed during backup")
        path.with_suffix(".json").write_text(json.dumps(dict(database=current,
                                                     backup_sha256=sha256(data).hexdigest())))
        print("Refreshed and verified backup", path.name, flush=True)
    set_overlay(True)
    try:
        check_config(json.loads(compose("config", "--format", "json")))
        restart_apps()
        print(docker("exec", "-i", BACKEND, "python", "-",
                     input=(ROOT / "integrations/chesssensei/warm_ky.py").read_bytes()).decode())
        verify()
    except Exception:
        rollback()
        raise
    check(all(info(f"chesssensei-{s}-1")["Id"] == baseline["containers"][s] for s in ("db","ollama")),
          "Database or model container changed")
    print("Game DB fingerprint unchanged:", fingerprint(DB,"chess","chesssensei") == current)


if __name__ == "__main__":
    actions = {"setup": setup, "enable": enable, "verify": verify, "rollback": rollback}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=actions)
    actions[parser.parse_args().action]()

