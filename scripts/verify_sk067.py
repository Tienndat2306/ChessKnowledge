"""Measure the new read and preview paths against the unchanged SK-06.6 demo snapshot."""
import argparse
import hashlib
import os
from pathlib import Path
import secrets
import subprocess
import time

from verify_sk066 import POLICY, ROOT, STUDY, docker, mount


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--admin", default="sk06demo143c62bceebb7e06-knowledge-admin-1")
    parser.add_argument("--output", type=Path, default=ROOT / ".venv-check/sk067.json")
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    snapshot = docker("exec", "-i", args.admin, "python", "-",
                      input=(STUDY / "snapshot.py").read_bytes(), timeout=30)
    if hashlib.sha256(snapshot).hexdigest() != POLICY["snapshot"]:
        raise ValueError("Snapshot changed. Freeze a new comparison.")
    password = secrets.token_hex(32)
    env = dict(os.environ, POSTGRES_PASSWORD=password, SK_DB_PASSWORD=password,
               SK_READ_TOKEN=secrets.token_hex(32))
    pg = docker("run", "--rm", "--pull=never", "-d", "--network", "none",
                "-e", "POSTGRES_PASSWORD", POLICY["postgres"], env=env).decode().strip()
    try:
        for _ in range(60):
            try:
                docker("exec", pg, "pg_isready", "-h", "127.0.0.1", "-U", "postgres")
                break
            except subprocess.CalledProcessError:
                time.sleep(0.5)
        else:
            raise TimeoutError("PostgreSQL")
        report = docker(
            "run", "--rm", "-i", "--pull=never", "--network", "container:" + pg,
            "-e", "SK_DB_PASSWORD", "-e", "SK_READ_TOKEN", "-e", "SK_DB_HOST=127.0.0.1",
            "-e", "SK_DB_USER=postgres", "-e", "SK_DB_NAME=postgres",
            *mount(ROOT / "evaluations", "/app/evaluations"), *mount(ROOT / "src", "/app/src"),
            "senseiknowledge:local", "python", "-m", "evaluations.sk067.run",
            input=snapshot, env=env, timeout=240)
        args.output.parent.mkdir(exist_ok=True, parents=True)
        with args.output.open("xb") as f:
            f.write(report)
        print(args.output)
    finally:
        docker("stop", "-t", "3", pg)


if __name__ == "__main__":
    main()
