"""Run SK-06.6 on an exact demo snapshot, with two disposable local services."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import time
from contextlib import ExitStack

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "evaluations/sk066"
POLICY = json.loads((STUDY / "protocol.json").read_text("utf8"))


def docker(*args, **kwargs):
    return subprocess.run(["docker", *args], check=True, stdout=subprocess.PIPE,
                          **kwargs).stdout


def mount(path, target, writable=False):
    return ["--mount", f"type=bind,source={path.resolve()},target={target}" +
            ("" if writable else ",readonly")]


def parity(admin, output):
    measurements = output / "measurements.json"
    data = json.loads(measurements.read_text("utf8"))
    cases = []
    for pair in json.loads((STUDY / "questions.json").read_text("utf8")):
        for lang in ("en", "vi"):
            key = pair["family"] + "-" + lang
            ids = data["rows"][key]["active"]["ids"]
            cases.append(dict(id=key, lang=lang, query=pair[lang], release=POLICY["release"],
                              chunks=[data["catalog"][lang][i]["chunk"] for i in ids]))
    count = docker("exec", "-i", admin, "python", "-c", (STUDY / "parity.py").read_text("utf8"),
                   input=json.dumps(cases).encode(), timeout=90)
    data["parity"] = int(count)
    measurements.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf8")
    grades = {key: dict(sha256=row["sha256"], language=None, address=None, correct=None,
                        citation=None, abstain=None, critical=None, note="")
              for key, row in data["answers"].items()}
    with (output / "grades.json").open("x", encoding="utf8") as handle:
        json.dump(grades, handle, indent=2)
        handle.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--admin", default="sk06demo143c62bceebb7e06-knowledge-admin-1")
    parser.add_argument("--models", type=Path, default=ROOT / ".venv-check/sk064i-models")
    parser.add_argument("--output", type=Path, default=ROOT / ".venv-check/sk066-run1")
    args = parser.parse_args()
    manifest = args.models / "manifests/registry.ollama.ai/library/qwen2.5/0.5b"
    if hashlib.sha256(manifest.read_bytes()).hexdigest() != POLICY["manifest"]:
        raise ValueError("Model manifest changed")
    snapshot = docker("exec", "-i", args.admin, "python", "-",
                      input=(STUDY / "snapshot.py").read_bytes(), timeout=30)
    if hashlib.sha256(snapshot).hexdigest() != POLICY["snapshot"]:
        raise ValueError("Demo changed. Freeze a new study before collecting results.")
    args.output.mkdir(parents=True, exist_ok=False)
    pwd = secrets.token_hex(32)
    env = dict(os.environ, POSTGRES_PASSWORD=pwd, SK_DB_PASSWORD=pwd)
    with ExitStack() as stack:
        def start(*args):
            cid = docker("run", "--pull=never", "--rm", "-d", *args, env=env).decode().strip()
            stack.callback(subprocess.run, ["docker", "stop", "-t", "3", cid], check=True)
            return cid

        pg = start("--network", "none", "-e", "POSTGRES_PASSWORD", POLICY["postgres"])
        for _ in range(40):
            try:
                docker("exec", pg, "pg_isready", "-h", "127.0.0.1", "-U", "postgres")
                break
            except subprocess.CalledProcessError:
                time.sleep(0.5)
        else:
            raise TimeoutError("PostgreSQL")
        network = "container:" + pg
        start("--network", network, "--cpus=4", "--memory=2400m",
              *mount(args.models, "/root/.ollama/models"),
              "-e", "OLLAMA_NO_CLOUD=1", "-e", "OLLAMA_HOST=127.0.0.1:11434",
              POLICY["ollama_image"])
        image = docker("image", "inspect", "senseiknowledge:local",
                       "--format", "{{.Id}}").decode().strip()
        subprocess.run([
            "docker", "run", "--pull=never", "--rm", "-i", "--network", network,
            "-e", "SK_DB_PASSWORD", "-e", "SK_DB_HOST=127.0.0.1", "-e", "SK_DB_USER=postgres",
            "-e", "SK_DB_NAME=postgres", "-e", "SK_EVAL_IMAGE=" + image,
            *mount(ROOT / "evaluations", "/app/evaluations"), *mount(ROOT / "src", "/app/src"),
            *mount(ROOT / "models", "/app/models"), *mount(args.output, "/out", True),
            image, "python", "-m", "evaluations.sk066.run"
        ], input=snapshot, env=env, check=True, timeout=2400)
    parity(args.admin, args.output)
    print(args.output.resolve())


if __name__ == "__main__":
    main()
