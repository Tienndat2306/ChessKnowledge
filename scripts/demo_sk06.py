"""Private local preview with a separate Compose project and synthetic permissions."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import subprocess

from init_admin import prompt_hash

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".env.sk06-demo"


def seed_preview(compose, root):
    run = ("run", "--rm", "-T", "--no-deps", "knowledge-worker")
    def worker(*cmd, answers=None):
        compose(*run, "python", "-m", "senseiknowledge.cli", *cmd, answers=answers, capture=True)

    worker("ingest", "fixtures/seed")
    worker("grant", "original.openings", "--evidence", "Demo-only")
    worker("validate", "--batch", "seed")
    worker("review", "--batch", "seed", answers="Demo\napprove\nDemo only\napprove\nDemo only\n")
    worker("publish", "--batch", "seed")
    worker("ingest", "fixtures/foundations")
    worker("grant", "original.foundations", "--evidence", "Demo-only")
    worker("validate", "--batch", "foundations-v1")
    inbox = root / "inbox"
    inbox.mkdir(exist_ok=True, parents=True)
    policy = dict(source_id="demo.games", owner="Demo", attribution="Demo", format="jsonl",
                  storage=True, evidence="Demo only", locator="inbox/synthetic.jsonl")
    (inbox / "demo.json").write_text(json.dumps(policy), encoding="utf8")
    (inbox / "synthetic.jsonl").write_text(
        '{"kind":"game","moves_uci":["e2e4","e7e5"],"result":"*"}\n{bad row\n', encoding="utf8")
    worker("register-source", "/data/inbox/demo.json")
    worker("collect", "demo.games", "--batch", "demo-games")


def preview(args):
    initial = not LOCAL.exists()
    if initial:
        if args.stop:
            raise SystemExit("The demo has not been initialized.")
        data = dict(project="sk06demo" + secrets.token_hex(8),
                    SK_DB_PASSWORD=secrets.token_hex(32),
                    SK_READ_TOKEN=secrets.token_hex(32))
        data["SK_ADMIN_PASSWORD_HASH"] = prompt_hash(data)
        with LOCAL.open("x", encoding="utf8") as stream:
            json.dump(data, stream)
    settings = json.loads(LOCAL.read_text("utf8"))
    project = settings.pop("project")
    required = {"SK_DB_PASSWORD", "SK_READ_TOKEN"}
    if not re.fullmatch(r"sk06demo[0-9a-f]{16}", project) or set(settings) not in (
        required | {"SK_ADMIN_TOKEN"}, required | {"SK_ADMIN_PASSWORD_HASH"}
    ):
        raise SystemExit("Unexpected preview settings")
    if not initial and not args.stop and (args.set_password or "SK_ADMIN_TOKEN" in settings):
        settings["SK_ADMIN_PASSWORD_HASH"] = prompt_hash(settings)
        settings.pop("SK_ADMIN_TOKEN", None)
        temporary = LOCAL.with_suffix(".sk06-demo.tmp")
        with temporary.open("x", encoding="utf8") as stream:
            json.dump(dict(project=project, **settings), stream)
        temporary.replace(LOCAL)
    env = dict(os.environ, **settings, SK_ADMIN_DEMO="1", SK_ADMIN_PORT="8093", SK_DB_NAME="skdemo", SK_DB_USER="skdemo",
               SK_DATA_ROOT=(ROOT / "data" / project).as_posix(), SK_SCHEDULE_WEB="0",
               SK_FEED_WEB="1" if args.allow_feeds else "0",
               SK_ADMIN_WEB="1" if args.allow_web else "0")

    def compose(*parts, answers=None, capture=False):
        result = subprocess.run(["docker", "compose", "-p", project, "-f", "compose.yaml", *parts],
                                cwd=ROOT, env=env, input=answers, check=True, capture_output=capture,
                                text=True, encoding="utf8", timeout=600)
        return result.stdout

    if args.stop:
        compose("--profile", "admin", "--profile", "schedule", "down")
        return
    compose("build", "knowledge-admin")
    compose("up", "-d", "--wait", "knowledge-db")
    run = ("run", "--rm", "-T", "--no-deps", "knowledge-worker")
    compose(*run, "alembic", "upgrade", "head")
    fresh = compose("exec", "-T", "knowledge-db", "psql", "-U", "skdemo", "-XAtq", "-c",
                    "SELECT count(*) FROM sources", capture=True).strip() == "0"
    if fresh:
        seed_preview(compose, Path(env["SK_DATA_ROOT"]))
    compose("up", "-d", "knowledge-admin", "knowledge-scheduler")
    print("Open http://127.0.0.1:8093/ and sign in as Admin.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-web", action="store_true", help="Enable individually authorized URL previews")
    parser.add_argument("--allow-feeds", action="store_true", help="Enable explicitly authorized chess feeds")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--set-password", action="store_true", help="Change the demo password")
    mode.add_argument("--stop", action="store_true")
    preview(parser.parse_args())
