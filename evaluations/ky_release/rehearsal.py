"""Disposable Compose rehearsal for the ChessSensei bridge. No host ports or player data."""
import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
from uuid import uuid4

from .heldout import ROOT, digest
from .score import check
from .sk069k import CANDIDATE, protocol


def stage_patch(chess, folder, patch):
    """Apply the reviewed patch only in a newly created directory, outside Git."""
    chess, folder = chess.resolve(strict=True), folder.resolve()
    check(chess not in folder.parents, "Use a staging directory outside ChessSensei")
    folder.mkdir()
    for name in ("backend/app", "backend/tests", "backend/migrations", "frontend/src"):
        shutil.copytree(chess / name, folder / name,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".env*", "*.sqlite*"))
    for name in ("pytest.ini", "alembic.ini", ".dockerignore", "tools/setup.py", "docs/PROGRESS.md",
                 "assets/linh-vat-chao-hoi.webp", "backend/Dockerfile", "backend/requirements.txt",
                 "frontend/index.html", "frontend/package.json", "frontend/package-lock.json",
                 "frontend/tsconfig.json", "frontend/vite.config.ts", "frontend/nginx.conf", "frontend/Dockerfile"):
        (folder / name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(chess / name, folder / name)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_CEILING_DIRECTORIES"] = str(folder.parent)
    subprocess.run(["git", "apply", "--no-index", "--whitespace=error", str(patch)],
                   check=True, cwd=folder, env=env)
    return env


def stage_candidate(chess, folder, *, final=False, regression=False):
    """Apply the archived candidate to its original ChessSensei baseline."""
    patch = ROOT / "integrations/chesssensei/SK069K.patch"
    check(digest(patch) == "64bbc520beeb83f2a64a781661202a4f5580b0b9066df3e181591d612012e555",
          "Candidate patch changed")
    env = stage_patch(chess, folder, patch)
    check("test_multiple_guards_on_a_checking_queen" in
          (folder / "backend/tests/test_ky_teaching.py").read_text("utf8"), "Patch not applied")
    if final or regression:
        extra = patch.with_name("SK069L.patch")
        check(digest(extra) == "0ce5b8f0cceeb556fa4ff6724e1780e9b0ad0f6405374ab5f6d0fdc1aa8912e1",
              "SK-06.9L patch drift")
        subprocess.run(["git", "apply", "--no-index", "--whitespace=error", str(extra)],
                       check=True, cwd=folder, env=env)
        check((folder / "backend/tests/test_ky_final.py").is_file(), "Missing SK-06.9L patch")
    if regression:
        extra = patch.with_name("SK069M.patch")
        check(digest(extra) == "4c533ed2d191c4415e1c8585f441f07093467ced4a7fde6b3be513bd43690524",
              "SK-06.9M patch drift")
        subprocess.run(["git", "apply", "--no-index", "--whitespace=error", str(extra)],
                       check=True, cwd=folder, env=env)
        check("test_exact_id_gap_abstains" in (folder / "backend/tests/test_knowledge.py").read_text("utf8"),
              "Missing SK-06.9M patch")
    print("Staged candidate:", folder)


def validate(config, enabled):
    services = config["services"]
    expected = {"frontend": {"app"}, "db": {"app"}, "ollama": {"ky"},
                "knowledge-api": {"storage", "retrieval"}, "knowledge-db": {"storage"},
                "backend": {"app", "ky", "retrieval"} if enabled else {"app", "ky"}}
    check(set(services) == set(expected), "Unexpected service")
    check(set(config["networks"]) == {"app", "ky", "storage", "retrieval"}
          and all(n == {"internal": True} for n in config["networks"].values()), "External network")
    for name, spec in services.items():
        env = spec.get("environment", {})
        check(not spec.get("ports") and set(spec["networks"]) == expected[name], "Exposed service")
        check(not spec.get("volumes") or (name == "ollama" and spec["volumes"] == [MODEL_MOUNT]),
              "Unexpected mount")
        check(not env.get("SENSEI_LINH_API_KEY") and "SK_ADMIN_PASSWORD_HASH" not in env,
              "Unexpected external provider or admin")
        check(("SENSEI_KNOWLEDGE_TOKEN" in env) == (enabled and name == "backend")
              and ("SK_READ_TOKEN" in env) == (name == "knowledge-api"), "Token boundary")
    env = services["backend"]["environment"]
    check(env.get("SENSEI_KNOWLEDGE_ENABLED", "0") == str(int(enabled)), "Wrong flag")
    if enabled:
        check(env["SENSEI_KNOWLEDGE_TOKEN"] and env["SENSEI_KNOWLEDGE_TOKEN"] ==
              services["knowledge-api"]["environment"]["SK_READ_TOKEN"], "Mismatched bridge")
        check(env.get("SENSEI_KNOWLEDGE_BASE_URL") == "http://senseiknowledge-api:8091"
              and env.get("SENSEI_KNOWLEDGE_TIMEOUT_MS") == "1200", "Bridge configuration")


MODEL_MOUNT = dict(type="volume", source="models", target="/root/.ollama/models",
                   read_only=True, volume={"subpath": "models"})


def docker(*args, timeout=180, **kwargs):
    return subprocess.run(["docker", *args], check=True, stdout=subprocess.PIPE,
                          timeout=timeout, **kwargs).stdout


def config_for(chess, empty, enabled, credentials):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("COMPOSE_", "SENSEI_", "SK_", "GOOGLE_", "CHESS_"))}
    env.update(credentials, SENSEI_KNOWLEDGE_TOKEN=credentials["SK_READ_TOKEN"], SENSEI_KNOWLEDGE_ENABLED="1")

    def services(root, overlays):
        flags = [item for f in ["compose.yaml", *overlays] for item in ("-f", str(root / f))]
        raw = docker("compose", "--env-file", str(empty), *flags, "config", "--format", "json", env=env)
        return json.loads(raw)["services"]

    game = services(chess, ["compose.ky.yaml"] + (["compose.knowledge.yaml"] if enabled else []))
    kb = services(ROOT, ["compose.knowledge.yaml"])
    config = dict(networks={n: {"internal": True} for n in ("app", "storage", "ky", "retrieval")},
                  volumes={"models": {"external": True, "name": "chesssensei_ky_models"}}, services={})
    for source, name, subnet in [(game, n, "app") for n in ("frontend", "backend", "ollama", "db")] + [
            (kb, "knowledge-db", "storage"), (kb, "knowledge-api", "storage")]:
        original = source[name]
        service = {k: original[k] for k in ("image", "environment", "healthcheck", "command") if k in original}
        service["networks"] = {subnet if k == "default" else k: v for k, v in original["networks"].items()}
        if name in ("db", "knowledge-db"):
            service["tmpfs"] = ["/var/lib/postgresql/data"]
        config["services"][name] = service
    app = config["services"]
    app["frontend"]["image"] = "sk069k-frontend:candidate"
    app["backend"]["image"] = "sk069k-backend:candidate"
    app["knowledge-api"]["image"] = "senseiknowledge:sk069e-demo"
    app["knowledge-api"]["environment"]["PGOPTIONS"] = "-c default_transaction_read_only=on"
    app["ollama"]["volumes"] = [MODEL_MOUNT]
    app["ollama"]["environment"]["OLLAMA_NOPRUNE"] = "1"
    validate(config, enabled)
    return config


def configure_final(config, enabled):
    backend = config["services"]["backend"]
    backend["image"] = "sk069l-ready:candidate"
    if enabled:
        backend["environment"]["SENSEI_KY_KEEP_WARM"] = "1"
    validate(config, enabled)


def probe(backend, enabled, study):
    # Exercise nginx and the real HTTP handler without exposing the rehearsal.
    script = """
import json, os, sys, httpx, uuid, time
data = json.load(sys.stdin)
enabled = data["enabled"]
assert ("SENSEI_KNOWLEDGE_TOKEN" in os.environ) == enabled
with httpx.Client(trust_env=False, timeout=100) as c:
    url = 'http://frontend/api/coach/sessions'
    assert c.get('http://frontend/api/health').raise_for_status().json()['status'] == 'ok'
    assert c.get(url + '/ky/status').raise_for_status().json()['state'] == 'ready'
    model = os.environ['SENSEI_KY_MODEL']
    tags = c.get('http://ollama:11434/api/tags').raise_for_status().json()['models']
    assert any(t['name'] == model and t['digest'] == data['digest'] for t in tags)
    if data['regression']:
        assert any(m['digest'] == data['digest'] for m in c.get('http://ollama:11434/api/ps').json()['models'])
    else:
        c.post('http://ollama:11434/api/generate', json=dict(model=model, stream=False, prompt='')).raise_for_status()
    for lang, question, expected in data['checks']:
        request = dict(mentor='sensei_ky', mode='ollama', request_id=uuid.uuid4().hex,
                       ui=lang, question=question)
        started = time.monotonic()
        reply = c.post(url + '/preview', json=request).raise_for_status().json()
        elapsed = round(time.monotonic() - started, 2)
        refs = reply.get('citations', [])
        assert reply['language'] == lang and reply['reply'].strip()
        if expected:
            assert reply['source'] == 'ollama' and len(refs) == 1, (expected,reply['source'])
            assert refs[0]['release_id'] == data['release'] and refs[0]['chunk_id'] == expected
        else:
            assert not refs
        print(lang, expected or 'no citation', reply['source'], elapsed, flush=True)
    history = {}
    for item in data['regression']:
        request = dict(mentor='sensei_ky', mode='ollama', request_id=uuid.uuid4().hex,
                       ui=item['lang'], question=item['question'])
        if item['parent']:
            previous = history[item['parent']]
            request['previous_lesson'] = {k:previous[k] for k in ('chunk_id','source_id','revision','release_id')}
        response = c.post(url + '/preview', json=request)
        if response.status_code == 429:
            time.sleep(61)
            response = c.post(url + '/preview', json=request)
        reply = response.raise_for_status().json()
        assert reply['source'] == 'ollama' and reply['language'] == item['lang'], item['id']
        ref, = reply['citations']
        assert ref['release_id'] == data['release'] and ref['chunk_id'] == item['chunk'], item['id']
        assert all(word in reply['reply'].casefold() for word in item['required']), item['id']
        if ref['chunk_id'].startswith('chess.wiki.'):
            assert 'CC BY-SA 4.0' in ref['attribution'] and 'oldid=' in ref['attribution']
        history[item['id']] = ref
        print(item['id'], ref['chunk_id'], flush=True)
    if data['regression']:
        assert any(m['digest'] == data['digest'] for m in c.get('http://ollama:11434/api/ps').json()['models'])
"""
    checks = [("en", "Explain Lichess 000Zo.", "lichess.puzzle.3030305a6f.en.r4.c01" if enabled else None)]
    if enabled:
        checks += [("vi", vi, target + (".vi.r2.c01" if family == "double" else ".vi.r4.c01"))
                   for family, target, _, _, vi, _ in study["pairs"]
                   if family in {"double", "reserve", "edge", "switch-last"}]
        checks.append(("en", "Explain Lichess 000zo.", None))
    regression = []
    if enabled and study["id"] == "sk069l-ready":
        from .sk069l import regression_checks, protocol as initial
        regression = regression_checks()
        question = next(row[3] for row in initial()["pairs"] if row[0] == "jump")
        regression.append(dict(id="jump-en", question=question, lang="en", parent=None,
                               chunk="chess.wiki.smothered.en.r1.c01", required=["jumps","intervening"]))
        for edition, names in (("initial", {"mate-open"}), ("second", {"vacated","bridge-open"})):
            for family, target, _, _, vi, _ in initial(edition)["pairs"]:
                if family in names:
                    regression.append(dict(id=family+"-vi", question=vi, lang="vi", parent=None,
                                           chunk=target+".vi.r4.c01", required=["thầy mời em"]))
    payload = dict(enabled=enabled, release=study["release"], checks=checks, digest=study["digest"],
                   regression=regression)
    print(docker("exec", "-i", backend, "python", "-c", script,
                 input=json.dumps(payload).encode(), timeout=800 if regression else 180).decode(), flush=True)


def rehearse(chess, db, temp, *, final=False, regression_image=None):
    from . import sk069l
    study = sk069l.protocol("ready") if final else protocol()
    pins = json.loads((sk069l.READY if final else CANDIDATE).read_bytes())
    for path in (ROOT / "contracts/v1").glob("*.json"):
        check(path.read_bytes() == (chess / "backend/tests/knowledge_v1" / path.name).read_bytes(),
              f"Contract mismatch in {path.name}")
    empty = temp / "empty"
    empty.touch()
    credentials = {key: secrets.token_hex(32) for key in ("POSTGRES_PASSWORD", "SK_DB_PASSWORD", "SK_READ_TOKEN")}
    on, off = (config_for(chess, empty, enabled, credentials) for enabled in (True, False))
    if final:
        configure_final(on, True)
        configure_final(off, False)
    if regression_image:
        check(final, "Regression requires the SK-06.9L inventory")
        pins["backend"] = regression_image
        for plan in (on, off):
            plan["services"]["backend"]["image"] = "sk069m:regression"
    for name in ("frontend", "backend", "knowledge-api", "ollama"):
        tag = on["services"][name]["image"]
        image = docker("image", "inspect", "--format", "{{.Id}}", tag).decode().strip()
        if name in ("knowledge-api", "ollama"):
            check(image == study["knowledge" if name == "knowledge-api" else name], "Image drift")
        elif name == "backend":
            check(image == pins["backend"], "Untested backend image")
        else:
            check(image == "sha256:fb747cc036a5b0cdf57ef8b17bcc6e8b2ef3279abd05c8d412314c6a61c2a633",
                  "Untested frontend image")
        print(name, image, flush=True)
    project = ("sk069l" if final else "sk069k") + uuid4().hex[:16]

    def compose(config, *args):
        return docker("compose", "--env-file", str(empty), "-p", project, "-f", "-", *args,
                      input=json.dumps(config).encode(), cwd=temp).decode().strip()

    def up(config, *names):
        compose(config, "up", "-d", "--pull", "never", "--no-build", "--wait", *names)

    try:
        up(on, "db", "knowledge-db", "ollama")
        backup = docker("exec", db, "pg_dump", "-Fc", "--no-owner", "--no-acl", "-U", "skdemo", "-d", "skdemo")
        clone = compose(on, "ps", "-q", "knowledge-db")
        docker("exec", "-i", clone, "pg_restore", "--exit-on-error", "-U", "knowledge",
               "-d", "senseiknowledge", "--no-owner", "--no-acl", input=backup)
        if final:
            sk069l.prepare_clone(clone, "knowledge", "senseiknowledge")
        up(on, "knowledge-api", "backend")
        if final:
            warm = (ROOT / "integrations/chesssensei/warm_ky.py").read_bytes()
            print(docker("exec", "-i", compose(on, "ps", "-q", "backend"), "python", "-",
                         input=warm).decode(), flush=True)
        up(on, "frontend")
        before = compose(on, "ps", "-q", "backend")
        if regression_image:
            from .sk069m import probe_regression
            probe_regression(before, study, regression_image)
        else:
            probe(before, True, study)
        # Recreate nginx as well. It resolves the backend address at startup.
        compose(off, "stop", "frontend")
        up(off, "backend")
        up(off, "frontend")
        after = compose(off, "ps", "-q", "backend")
        check(before != after, "Rollback did not replace the backend")
        probe(after, False, study)
    finally:
        compose(on, "down", "--volumes", "--timeout", "3")
    print("Isolated bridge and rollback passed. No deployment performed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chess-root", type=Path, required=True)
    parser.add_argument("--db", default="sk06demo143c62bceebb7e06-knowledge-db-1")
    parser.add_argument("--stage", type=Path, help="Only prepare a patched copy in a new directory")
    parser.add_argument("--sk069l", action="store_true", help="Use the final teaching and startup candidate")
    args = parser.parse_args()
    chess = args.chess_root.resolve(strict=True)
    if args.stage:
        stage_candidate(chess, args.stage.resolve(), final=args.sk069l)
    else:
        with tempfile.TemporaryDirectory(prefix="sk069k-") as directory:
            rehearse(chess, args.db, Path(directory), final=args.sk069l)
