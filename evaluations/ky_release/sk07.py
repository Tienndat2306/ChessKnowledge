"""Build or run the local shared-library Academy on the existing isolated 8081 stack."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile
from urllib.request import Request
from uuid import uuid4

from . import pilot_sk069n as pilot
from .heldout import ROOT
from .rehearsal import docker, stage_patch
from .score import check

IMAGES = ROOT / "data/sk07-images.json"
TEACHERS = {"sensei_ky", "co_linh", "sensei_ma", "sensei_huyen"}
SOURCE = ROOT / "data/sk07"


def stage(chess, folder):
    folder.parent.mkdir(parents=True, exist_ok=True)
    stage_patch(chess, folder, ROOT / "integrations/chesssensei/SK07.patch")
    check((folder / "backend/app/coach/library.py").is_file(), "Missing shared library")
    print("Staged private Academy:", folder)


def image_id(name):
    return docker("image", "inspect", name, "--format", "{{.Id}}").decode().strip()


def build():
    source = SOURCE
    check((source / "frontend/dist/index.html").is_file(), "Build the staged frontend first")
    pins = {}
    for service, base, expected in [("backend", "sk069m:regression", pilot.PINS["backend"]),
                                    ("frontend", "sk069j-frontend:local", pilot.FRONTEND)]:
        check(image_id(base) == expected, "Base image drift")
        with tempfile.TemporaryDirectory(dir=ROOT / "data") as tmp:
            folder = Path(tmp)
            if service == "backend":
                shutil.copytree(source / "backend/app/coach", folder / "coach",
                                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".env*"))
                steps = "COPY coach/ /app/backend/app/coach/"
            else:
                shutil.copytree(source / "frontend/dist", folder / "dist")
                shutil.copyfile(source / "frontend/nginx.conf", folder / "nginx.conf")
                steps = ("COPY nginx.conf /etc/nginx/conf.d/default.conf\n"
                         "COPY dist/ /usr/share/nginx/html/")
            (folder / "Dockerfile").write_text(f"FROM {base}\n{steps}\n", encoding="utf8")
            tag = f"sk07-{service}:trial"
            docker("build", "--network=none", "--pull=false", "-t", tag, str(folder))
            pins[service] = image_id(tag)
    IMAGES.write_text(json.dumps(pins, indent=2), encoding="utf8")
    print(pins)


def configure():
    pins = json.loads(IMAGES.read_bytes())
    pilot.COMPOSE = (*pilot.COMPOSE, "-f", str(ROOT / "compose.sk07.yaml"))
    pilot.PINS = dict(pilot.PINS, backend=pins["backend"])
    pilot.FRONTEND = pins["frontend"]


def verify():
    pilot.verify()
    with pilot.HTTP.open(pilot.URL + "/api/coach/sessions/library/mentors", timeout=10) as response:
        check(set(json.load(response)) == TEACHERS, "Unexpected library mentors")
    with pilot.HTTP.open(pilot.URL + "/api/senseis", timeout=10) as response:
        roster = json.load(response)["mentors"]
        check({m["code"] for m in roster if "chat" in m["actions"]} == TEACHERS, "Chat missing")
    for mentor in sorted(TEACHERS):
        payload = dict(mentor=mentor, mode="ollama", ui="en", request_id=uuid4().hex,
                       question="Can you explain the solution for the exact Lichess ID 003EP?")
        req = Request(pilot.URL + "/api/coach/sessions/preview", json.dumps(payload).encode(),
                      {"Content-Type": "application/json"})
        with pilot.HTTP.open(req, timeout=45) as response:
            answer = json.load(response)
        check(answer["language"] == "en" and answer["source"] == "fallback"
              and "no reviewed lesson" in answer["reply"] and "003EP" in answer["reply"]
              and not answer.get("citations"), mentor + " confused a missing case-sensitive ID")
        print(mentor, "declined 003EP without a citation")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["stage", "build", "start", "verify", "checkpoint", "stop"])
    parser.add_argument("--chess-root", type=Path)
    args = parser.parse_args()
    action = args.action
    if action == "stage":
        if not args.chess_root:
            parser.error("stage requires --chess-root pointing to the SK-06.9P tree")
        stage(args.chess_root, SOURCE)
    elif action == "build":
        build()
    else:
        configure()
        {"start": pilot.start, "verify": verify, "checkpoint": pilot.checkpoint,
         "stop": lambda: pilot.compose("stop")}[action]()
