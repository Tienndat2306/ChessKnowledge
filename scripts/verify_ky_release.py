"""Benchmark one arm at a time. Only the disposable containers see test credentials."""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import secrets
import subprocess
import time

from verify_sk066 import docker, mount, ROOT

DIR = ROOT / "evaluations/ky_release"
STUDY = json.loads((DIR / "study.json").read_bytes())


def prepare(args, env, start, network, study, extra_mount):
    backup = docker("exec", args.db, "pg_dump", "-Fc", "--no-owner", "--no-acl",
                    "-U", "skdemo", "-d", "skdemo", timeout=60)
    pg = start(*network, "-e", "POSTGRES_PASSWORD", "postgres:16.11-bookworm",
               "postgres", "-c", "listen_addresses=127.0.0.1")
    for _ in range(40):
        try:
            docker("exec", pg, "pg_isready", "-h", "127.0.0.1", "-U", "postgres")
            break
        except subprocess.CalledProcessError:
            time.sleep(0.5)
    else:
        raise TimeoutError("PostgreSQL")
    docker("exec", "-i", pg, "pg_restore", "--exit-on-error", "-U", "postgres",
           "-d", "postgres", "--no-owner", "--no-acl", input=backup, timeout=90)
    cmd = ["python", "-m", "evaluations.ky_release.service"]
    api = start(*network, "-e", "SK_DB_HOST=127.0.0.1", "-e", "SK_DB_NAME=postgres",
                "-e", "SK_DB_USER=postgres", "-e", "SK_DB_PASSWORD", "-e", "SK_READ_TOKEN",
                *mount(ROOT / "evaluations", "/app/evaluations"),
                *extra_mount("/app/evaluations/ky_release"),
                *mount(ROOT / "models", "/app/models"), study["knowledge"], *cmd, args.arm)
    try:
        probes = docker("exec", api, *cmd, "probe", args.arm, timeout=120)
    except subprocess.CalledProcessError:
        subprocess.run(["docker", "logs", "--tail", "15", api])
        raise
    (args.output / (args.arm + "-direct.jsonl")).write_bytes(probes)


def evaluate(args):
    arm = args.arm
    args.output.mkdir(parents=True, exist_ok=True)
    output = args.output / (arm + ".jsonl")
    if output.exists():
        raise FileExistsError(output)
    study = STUDY
    snapshot = args.snapshot
    if snapshot:
        pins = json.loads(snapshot.read_bytes())
        if set(pins) != {"release", "backend", "knowledge"}:
            raise ValueError("Only release and image IDs may change in a regression run")
        study = STUDY | pins
        # Freeze the effective manifest for both containers and preserve the original study.
        with (args.output / "study.json").open("x", encoding="utf8", newline="\n") as fp:
            json.dump(study, fp, ensure_ascii=False, indent=2)

    def extra_mount(directory):
        return mount(args.output / "study.json", directory + "/study.json") if snapshot else []

    password, token = secrets.token_hex(32), secrets.token_hex(32)
    env = dict(os.environ, POSTGRES_PASSWORD=password, SK_DB_PASSWORD=password,
               SK_READ_TOKEN=token, SENSEI_KNOWLEDGE_TOKEN=token)
    with ExitStack() as stack:
        def start(*parts):
            cid = docker("run", "--rm", "-d", "--pull=never", *parts, env=env).decode().strip()
            stack.callback(subprocess.run, ["docker", "stop", "-t", "3", cid],
                           check=True, stdout=subprocess.DEVNULL)
            return cid

        ollama = start("--network", "none", "--cpus=6", "--memory=3500m", "--mount",
                       f"type=volume,source={args.volume},target=/root/.ollama/models,volume-subpath=models,readonly",
                       "-e", "OLLAMA_NO_CLOUD=1", "-e", "OLLAMA_HOST=127.0.0.1:11434", STUDY["ollama"])
        network = ["--network", "container:" + ollama]
        if arm != "off":
            prepare(args, env, start, network, study, extra_mount)
        with output.open("xb") as handle:
            subprocess.run(["docker", "run", "--rm", "--pull=never", *network,
                *mount(DIR, "/bench"), *extra_mount("/bench"), "-e", "PYTHONPATH=/app/backend",
                "-e", "DATABASE_URL=sqlite:////tmp/ky-evaluation.db",
                "-e", "SENSEI_KY_BASE_URL=http://127.0.0.1:11434",
                "-e", "SENSEI_KY_MODEL=" + STUDY["model"],
                "-e", "SENSEI_KNOWLEDGE_ENABLED=" + str(int(arm != "off")),
                "-e", "SENSEI_KNOWLEDGE_BASE_URL=http://127.0.0.1:8091",
                "-e", "SENSEI_KNOWLEDGE_TOKEN", study["backend"],
                "python", "/bench/turns.py", arm], env=env, check=True, stdout=handle, timeout=1400)
        print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=STUDY["arms"])
    parser.add_argument("--volume", default="chesssensei_ky_models")
    parser.add_argument("--db", default="sk06demo143c62bceebb7e06-knowledge-db-1")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, help="Regression pins for a fresh output directory")
    evaluate(parser.parse_args())
