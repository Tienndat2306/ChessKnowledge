"""Manage the loopback-only Academy without changing the normal game."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / ".env.sk069g"
COMPOSE = ["docker", "compose", "-p", "sk069g", "-f", "compose.sk069g.yaml"]


def run(*args, env=None):
    return subprocess.check_output(["docker", *args], cwd=ROOT, env=env, timeout=30).decode().strip()


def start():
    demo = json.loads((ROOT / ".env.sk06-demo").read_bytes())
    project = demo["project"]
    if not re.fullmatch("sk06demo[0-9a-f]{16}", project):
        raise SystemExit("Unexpected demo project")
    db = project + "-knowledge-db-1"
    if run("inspect", "--format", "{{.State.Running}}", db) != "true":
        run("start", db)
    for _ in range(40):
        if run("inspect", "--format", "{{.State.Health.Status}}", db) == "healthy":
            break
        time.sleep(1)
    else:
        raise SystemExit("Demo PostgreSQL is not ready")
    study = json.loads((ROOT / "evaluations/ky_release/sk069f.json").read_bytes())
    release = run("exec", db, "psql", "-U", "skdemo", "-XAtqc",
                  "SELECT release_id,count(*) FROM releases JOIN release_members USING(release_id) "
                  "JOIN revisions USING(document_id,revision) JOIN eligible_sources USING(source_id) "
                  "WHERE active AND revisions.status='published' GROUP BY release_id")
    if release != f"{study['release']}|{study['editions']}":
        raise SystemExit("Check the active demo release and source eligibility before starting")
    for image, key in (("senseiknowledge:sk069e-demo", "knowledge"), ("ollama/ollama:latest", "ollama")):
        if run("image", "inspect", "--format", "{{.Id}}", image) != study[key]:
            raise SystemExit(f"Unexpected local image for {key}")
    if not PRIVATE.exists():
        with PRIVATE.open("x", encoding="utf8") as fp:
            json.dump(dict(game=secrets.token_hex(32), read=secrets.token_hex(32)), fp)
    settings = json.loads(PRIVATE.read_bytes())
    if not all(re.fullmatch("[a-f0-9]{64}", settings[k]) for k in ("game", "read")):
        raise SystemExit("Invalid private pilot settings")
    env = dict(os.environ, PILOT_DEMO_NETWORK=project + "_default",
               PILOT_GAME_PASSWORD=settings["game"], PILOT_READ_TOKEN=settings["read"],
               PILOT_DEMO_PASSWORD=demo["SK_DB_PASSWORD"])
    subprocess.run([*COMPOSE, "up", "-d", "--no-build", "--pull", "never", "--wait",
                    "--wait-timeout", "160"], cwd=ROOT, env=env, check=True)
    print("Personal Academy: http://ky.localhost:8081/#academy/ky")


def warm():
    """Load the existing private model without a user turn or history."""
    program = """
import httpx
import os

url = "http://ollama:11434"
model = "qwen3:1.7b"
if os.environ.get("SENSEI_KY_BASE_URL") != url or os.environ.get("SENSEI_KY_MODEL") != model:
    raise SystemExit("Unexpected private model configuration")
with httpx.Client(base_url=url, timeout=120, trust_env=False) as client:
    result = client.post("/api/generate", json=dict(model=model, prompt="", stream=False,
                                                   keep_alive="3m")).raise_for_status().json()
    if result.get("model") != model or not result.get("done"):
        raise SystemExit("The private model did not finish loading")
"""
    subprocess.run(["docker", "exec", "-i", "sk069g-backend-1", "python", "-"],
                   input=program.encode(), cwd=ROOT, check=True, timeout=130)
    print("Master Ky is ready on the personal trial.")


def stop():
    # Stop remains available even if the demo and its settings have been removed.
    env = dict(os.environ, PILOT_DEMO_NETWORK="unused", PILOT_GAME_PASSWORD="unused",
               PILOT_DEMO_PASSWORD="unused", PILOT_READ_TOKEN="unused")
    subprocess.run([*COMPOSE, "stop"], cwd=ROOT, env=env, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    actions = {"start": start, "warm": warm, "stop": stop}
    parser.add_argument("action", choices=actions)
    args = parser.parse_args()
    actions[args.action]()
