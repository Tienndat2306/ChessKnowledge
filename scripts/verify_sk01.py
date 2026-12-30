"""Run SK-01 acceptance checks in a disposable, isolated Compose project."""
import argparse
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from senseiknowledge.admin_password import hash_password


def verify(data_dir, *, cached=False, corpus_check=None, dashboard_check=None):
    project = "sk01check" + secrets.token_hex(8)
    password = secrets.token_urlsafe(18)
    env = dict(os.environ, SK_DB_NAME="skcheck", SK_DB_USER="skcheck",
               SK_ADMIN_PASSWORD_HASH=hash_password(password), SK_ADMIN_PORT="0", SK_ADMIN_WEB="0", SK_FEED_WEB="0",
               SK_DB_PASSWORD=secrets.token_hex(32), SK_READ_TOKEN=secrets.token_hex(32),
               SK_DATA_ROOT=Path(data_dir).as_posix(), SK_HTTP_PORT="0", SK_SEARCH_MODE="lexical")

    def compose(*args, capture=False, answers=None):
        print(f"[{project}] docker compose {' '.join(args)}", flush=True)
        return subprocess.run(
            ["docker", "compose", "-f", "compose.yaml", "-p", project, *args],
            env=env, cwd=ROOT, check=True, text=True,
            stdin=subprocess.DEVNULL if answers is None else None, input=answers,
            encoding="utf-8", stdout=subprocess.PIPE if capture else None,
            timeout=180 if args[0] == "run" else 900,
        ).stdout

    def sql(statement):
        return compose("exec", "-T", "knowledge-db", "psql", "-XAtq", "-v", "ON_ERROR_STOP=1",
                       "-U", "skcheck", "-d", "skcheck", "-c", statement, capture=True).strip()

    compose("--profile", "tools", "config", "--quiet")
    build_flags = [] if cached else ["--no-cache"]
    compose("build", *build_flags, "knowledge-api")
    run = ("run", "--rm", "-T", "--interactive=false", "--no-deps", "--pull", "never")
    try:
        compose("up", "-d", "--wait", "knowledge-db")
        compose(*run, "-e", "SK_TEST_POSTGRES=1", "knowledge-worker",
                "python", "-u", "-m", "pytest", "-v", "-p", "no:cacheprovider")
        compose(*run, "knowledge-worker", "alembic", "upgrade", "head")
        sql("CREATE TABLE persistence_probe (value text); "
            "INSERT INTO persistence_probe VALUES ('retained')")
        compose("up", "-d", "--force-recreate", "--wait", "knowledge-db")
        if sql("SELECT value FROM persistence_probe") != "retained":
            raise RuntimeError("Volume persistence check failed")
        if sql("SELECT version_num FROM alembic_version") != "sk065_review":
            raise RuntimeError("Unexpected migration revision")
        compose("up", "-d", "--wait", "knowledge-api")
        address = compose("port", "knowledge-api", "8091", capture=True).strip()
        host, port = address.rsplit(":", 1)
        if host != "127.0.0.1" or not int(port):
            raise RuntimeError("Unexpected API binding")
        env["SK_HTTP_PORT"] = port
        subprocess.run([sys.executable, "scripts/smoke.py"], cwd=ROOT, env=env, check=True)
        if corpus_check:
            corpus_check(compose, port, env["SK_READ_TOKEN"])
        if dashboard_check:
            dashboard_check(compose, port, env["SK_READ_TOKEN"], password, Path(data_dir))
    finally:
        # Only this invocation's random project owns the disposable volume.
        compose("--profile", "admin", "--profile", "schedule", "down", "--volumes")
    print("SK-01 acceptance checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cached", action="store_true", help="Reuse unchanged image layers on retry")
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="sk01-") as directory:
            verify(directory, cached=args.cached)
    except KeyboardInterrupt:
        raise SystemExit("SK-01 interrupted before completion. Retry with --cached.") from None
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"SK-01 incomplete. {exc}") from None
