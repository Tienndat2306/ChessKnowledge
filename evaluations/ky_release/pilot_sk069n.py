"""Operate only the local SK-06.9N Academy, independent of both other projects."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
import re
import secrets
from urllib.request import build_opener, ProxyHandler, Request
from uuid import uuid4

from .heldout import ROOT
from .rehearsal import docker
from .score import check
from .sk069n import protocol
from .sk069n_backup import (BACKUPS, PINS, dump, fingerprint, restore, restored, sql, verified_dump,
                             verify_release)

PRIVATE = ROOT / ".env.sk069n"
FRONTEND = "sha256:565f6260c2f09815a35d7e124222162109aed8f277b8be7c4c382f134da94361"
URL = "http://127.0.0.1:8081"
HTTP = build_opener(ProxyHandler({}))
COMPOSE = ("compose", "-p", "sk069n", "--env-file", str(PRIVATE), "-f", str(ROOT / "compose.sk069n.yaml"))
PORTS = {"80/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8081"}]}


def compose(*args):
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("PILOT_", "COMPOSE_"))}
    return docker(*COMPOSE, *args, env=clean, timeout=240)


def up(*names):
    compose("up", "-d", "--pull", "never", "--no-build", "--wait", "--wait-timeout", "165", *names)


def check_plan():
    services = json.loads(compose("config", "--format", "json"))["services"]
    pins = dict(backend=PINS["backend"], frontend=FRONTEND, ollama=protocol()["ollama"],
                **{"knowledge-api": PINS["knowledge"]})
    check(set(services) == set(pins) | {"db", "knowledge-db"}, "Unexpected services")
    for name, service in services.items():
        if name in pins:
            actual = docker("image", "inspect", service["image"], "--format", "{{.Id}}").decode().strip()
            check(actual == pins[name], "Image drift in " + name)
        ports = service.get("ports", [])
        if name == "frontend":
            check(len(ports) == 1 and ports[0]["host_ip"] == "127.0.0.1"
                  and str(ports[0]["published"]) == "8081" and ports[0]["target"] == 80, "Wrong port")
        else:
            check(not ports, "Unexpected port")
    return services


def initialize():
    if not PRIVATE.exists():
        with PRIVATE.open("x", encoding="ascii") as f:
            for key in ("ADMIN_PASSWORD", "GAME_PASSWORD", "READER_PASSWORD", "READ_TOKEN"):
                print(f"PILOT_{key}={secrets.token_hex(32)}", file=f)
    services = check_plan()
    up("db", "knowledge-db")
    metadata = json.loads((BACKUPS / "checks.json").read_bytes())
    for name, service, user, db in (("trial", "db", "chess", "chesssensei"),
                                    ("release", "knowledge-db", "postgres", "senseiknowledge")):
        cid = "sk069n-" + service + "-1"
        if sql(cid, "SELECT count(*) FROM pg_tables WHERE schemaname='public'", user, db) == "0":
            restore(cid, verified_dump(name), user, db)
            check(fingerprint(cid, user, db) == metadata[name]["fingerprint"], "Restored content differs")
            print(name, "restored from verified backup")
    cid, user, db = "sk069n-knowledge-db-1", "postgres", "senseiknowledge"
    verify_release(cid, db=db)
    if not sql(cid, "SELECT 1 FROM pg_roles WHERE rolname='ky_reader'", user, db):
        password = services["knowledge-api"]["environment"]["SK_DB_PASSWORD"]
        check(re.fullmatch("[a-f0-9]{64}", password), "Unexpected generated credential")
        sql(cid, f"""
        BEGIN;
        CREATE ROLE ky_reader LOGIN PASSWORD '{password}';
        ALTER ROLE ky_reader SET default_transaction_read_only=on;
        GRANT SELECT ON releases, release_members, chunks, revisions, documents,
                        examples, eligible_sources TO ky_reader;
        COMMIT;
        """, user, db)
    check(sql(cid, "SELECT has_table_privilege('ky_reader','revisions','SELECT'),"
              "has_table_privilege('ky_reader','revisions','UPDATE')", user, db) == "t|f",
          "Unexpected reader grants")
    print("Verified 106 bilingual pairs and read-only retrieval role.")


def start():
    initialize()
    up("knowledge-api", "ollama", "backend")
    print(docker("exec", "-i", "sk069n-backend-1", "python", "-",
                 input=(ROOT / "integrations/chesssensei/warm_ky.py").read_bytes()).decode())
    up("frontend")
    print(URL + "/#academy/ky")


def verify():
    services = check_plan()
    for name in services:
        state = json.loads(docker("inspect", "sk069n-" + name + "-1"))[0]
        check(state["State"]["Health"]["Status"] == "healthy", name + " unhealthy")
        ports = state["HostConfig"]["PortBindings"]
        check(ports == PORTS if name == "frontend" else not ports, "Unexpected binding")
        if name == "ollama":
            check(any(v["Name"] == "chesssensei_ky_models" and not v["RW"] for v in state["Mounts"]),
                  "Expected read-only model")
    net = json.loads(docker("network", "inspect", "sk069n_retrieval"))[0]
    check(net["Internal"] and {v["Name"] for v in net["Containers"].values()}
          == {"sk069n-knowledge-api-1", "sk069n-backend-1"}, "Unexpected retrieval network")
    with HTTP.open(URL + "/", timeout=10) as resp:
        check(b'<div id="root"' in resp.read(), "Frontend unavailable")
    with HTTP.open(URL + "/api/coach/sessions/ky/status", timeout=10) as resp:
        check(json.load(resp)["state"] == "ready", "Model unavailable")
    for lang, question, chunk, terms in [
        ("vi", "Thầy cho em hỏi sau khi hậu ăn quân trong Lichess 003cs thì cần tính tiếp đòn phản công nào?",
         "lichess.puzzle.3030336373.vi.r4.c01", ("Qxe5","Rc1+","Kf2")),
        ("en", "Can you explain the solution for the exact Lichess ID 003EP?", None, ("no reviewed lesson","003EP")),
        ("en", "Explain the skewer when the king is in front of the queen.",
         "chess.wiki.skewer.en.r1.c01", ("exposes the queen",))]:
        payload = dict(mentor="sensei_ky", mode="ollama", ui=lang, request_id=uuid4().hex, question=question)
        request = Request(URL + "/api/coach/sessions/preview", json.dumps(payload).encode(),
                          {"Content-Type": "application/json"})
        with HTTP.open(request, timeout=65) as response:
            answer = json.load(response)
        check(answer["language"] == lang and all(t in answer["reply"] for t in terms), "Wrong lesson")
        if chunk:
            ref, = answer["citations"]
            check(answer["source"] == "ollama" and ref["chunk_id"] == chunk
                  and ref["release_id"] == PINS["release"], "Citation mismatch")
            if chunk.startswith("chess.wiki"):
                check("CC BY-SA 4.0" in ref["attribution"] and "oldid=" in ref["attribution"], "Missing credit")
        else:
            check(answer["source"] == "fallback" and not answer.get("citations"), "Unsupported lesson")
        print(lang, chunk or "missing ID declined")
    print("Private Academy verified", PINS["release"])


def checkpoint():
    """Verify logical backups in isolated PostgreSQL instances, leaving the trial online."""
    check_plan()
    folder = BACKUPS.parent / datetime.now(timezone.utc).strftime("checkpoint-%Y%m%dT%H%M%SZ")
    folder.mkdir()
    report = {}
    for name, service, user, db in (("trial", "db", "chess", "chesssensei"),
                                    ("release", "knowledge-db", "postgres", "senseiknowledge")):
        cid = "sk069n-" + service + "-1"
        before = fingerprint(cid, user, db)
        path = folder / (name + ".dump")
        path.write_bytes(dump(cid, user, db))
        data = path.read_bytes()
        with restored(data) as clone:
            check(fingerprint(clone) == before, "Data changed during backup or restore failed")
            if name == "release":
                verify_release(clone)
        report[name] = dict(sha256=sha256(data).hexdigest(), fingerprint=before)
        print(name, "verified on a disposable restore")
    (folder / "checks.json").write_text(json.dumps(report, indent=2))
    print(folder)


if __name__ == "__main__":
    actions = {"prepare": initialize, "start": start, "verify": verify,
               "checkpoint": checkpoint, "stop": lambda: compose("stop")}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=actions)
    actions[parser.parse_args().action]()
