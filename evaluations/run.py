"""Offline SK-04 driver. Execute one arm per process against a disposable database."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tempfile
import threading
import time

from alembic import command
from alembic.config import Config
import httpx
import psutil
from sqlalchemy import create_engine, text
import uvicorn

from senseiknowledge import review
from senseiknowledge.api import create_app
from senseiknowledge.contracts import Lookup, Result
from senseiknowledge.ingest import ingest
from senseiknowledge.settings import database_url
from senseiknowledge.validation import replay

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PG = "pgvector/pgvector@sha256:e6d8e5e37ceb25639628e11ca011b90ff6f2b7beb9c2698b2575f3b0038a4c30"


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=90).strip()


def port(container, internal):
    host, value = docker("port", container, f"{internal}/tcp").split(":")
    if host != "127.0.0.1" or not int(value):
        raise RuntimeError("Loopback binding required")
    return value


def resources(container):
    data = docker("exec", container, "cat", "/sys/fs/cgroup/cpu.stat", "/sys/fs/cgroup/memory.peak")
    return dict(cpu_s=int(data.splitlines()[0].split()[1])/1e6, peak_bytes=int(data.splitlines()[-1]))


def corpus(folder):
    batch = read(HERE / "protocol.json")["corpus"]
    files = []
    for lang in ("en", "vi"):
        vi = lang == "vi"
        seed = read(ROOT / "fixtures/seed" / (lang + ".json"))
        lessons = [seed]
        for name, en_title, vi_title, en_body, vi_body, aliases in read(HERE / "corpus.json"):
            cid = "chess.eval." + name
            lessons.append(dict(concept_id=cid, document_id=cid+"."+lang, revision=1, domain="chess",
                                topic=name, difficulty="beginner", language=lang, aliases=aliases,
                                title=vi_title if vi else en_title, text=vi_body if vi else en_body))
        for item in lessons:
            filename = item["document_id"] + ".json"
            save(folder/filename, item | {"source_id":batch})
            files.append(filename)
    save(folder/"manifest.json", dict(batch_id=batch, source_id=batch, files=files, storage=True,
         owner="SenseiKnowledge", locator="synthetic/sk04", attribution="Synthetic test corpus"))
    return batch


@contextmanager
def database(build=corpus, expected_chunks=16):
    password = secrets.token_hex(32)
    os.environ.update(SK_DB_PASSWORD=password, SK_READ_TOKEN=secrets.token_hex(32),
                      SK_DB_NAME="evaluation", SK_DB_HOST="127.0.0.1", SK_DB_USER="postgres",
                      SK_SEARCH_MODE="lexical", POSTGRES_PASSWORD=password)
    container = docker("run", "--rm", "-d", "-p", "127.0.0.1::5432", "-e", "POSTGRES_PASSWORD",
                       "-e", "POSTGRES_DB=evaluation", PG)
    try:
        os.environ["SK_DB_PORT"] = port(container, 5432)
        for _ in range(50):
            if "accepting connections" in docker("exec",container,"sh","-c",
                    "pg_isready -h 127.0.0.1 -U postgres -d evaluation || true"):
                break
            time.sleep(.25)
        command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
        db = create_engine(database_url())
        try:
            with tempfile.TemporaryDirectory() as directory, db.begin() as conn:
                folder = Path(directory)
                batch = build(folder)
                ingest(conn, folder)
                review.grant(conn, batch, "disposable evaluation only")
                conn.execute(text("""UPDATE sources SET permitted_uses=permitted_uses ||
                              '{"embedding": true}'::jsonb WHERE source_id=:source"""), dict(source=batch))
                review.validate(conn, batch)
                for item in review.batch_rows(conn, batch):
                    review.decide(conn, item["document_id"], 1, "simulation", "approved", "benchmark only")
                release = review.publish(conn, batch)
                if conn.scalar(text("SELECT count(*) FROM chunks")) != expected_chunks:
                    raise RuntimeError("Unexpected benchmark corpus")
            yield db, release, container
        finally:
            db.dispose()
    finally:
        docker("stop", container)


@contextmanager
def api(searcher):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(create_app(searcher=searcher), access_log=False,
                                               log_level="warning", proxy_headers=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(.05)
            yield f"http://127.0.0.1:{sock.getsockname()[1]}"
        finally:
            server.should_exit = True
            thread.join(timeout=10)


def lookup(case):
    return Lookup(request_id=secrets.token_hex(16), language=case["language"],
                  query=case["question"], domain=case["domain"], top_k=3)


def measure(url, cases, arm, release, protocol):
    records = []
    with httpx.Client(base_url=url, trust_env=False, timeout=5,
                      headers={"Authorization":"Bearer " + os.environ["SK_READ_TOKEN"]}) as client:
        client.get("/health/ready").raise_for_status()
        for repeat in range(protocol["retrieval_repeats"]):
            for case in cases:
                if records and len(records) % 54 == 0:
                    # Preserve the service's 60 requests/minute limit and leave room for Ky.
                    time.sleep(60.1 - time.monotonic() % 60)
                query = lookup(case)
                start = time.perf_counter()
                response = client.post("/v1/retrieve", json=query.model_dump())
                ms = round(1000*(time.perf_counter()-start), 2)
                result = Result.model_validate_json(response.raise_for_status().content)
                result.check_request(query)
                if result.strategy != arm or result.release_id != release:
                    raise RuntimeError("Strategy or snapshot changed")
                for hit in result.hits:
                    if hit.example:
                        replay(hit.example)
                records.append(dict(id=case["id"], repeat=repeat, ms=ms,
                                    hits=[h.concept_id for h in result.hits],
                                    examples=sum(h.example is not None for h in result.hits)))
    return records


def teacher(args, url=""):
    env = {k:v for k,v in os.environ.items() if not k.startswith(("SK_", "SENSEI_", "POSTGRES_", "PYTHONPATH"))}
    env.update(SENSEI_KY_BASE_URL="http://127.0.0.1:"+port(args.ollama,11434),
               SENSEI_KNOWLEDGE_BASE_URL=url, SENSEI_KNOWLEDGE_TOKEN=os.getenv("SK_READ_TOKEN",""),
               SENSEI_KNOWLEDGE_TIMEOUT_MS="1200", PYTHONUTF8="1")
    before = resources(args.ollama)
    with tempfile.TemporaryDirectory() as tmp:
        # The frozen v1 driver reads its inputs relative to its own file.
        driver = Path(tmp) / "ky.py"
        shutil.copyfile(HERE/"ky.py", driver)
        for name in ("questions.json", "protocol.json"):
            shutil.copyfile(args.study/name, driver.parent/name)
        subprocess.run([args.python, driver, args.chess, args.arm, args.output/(args.arm+".jsonl")],
                       env=env, check=True, timeout=60 + 42 * sum(c["ky"] for c in read(args.study/"questions.json")))
    after = resources(args.ollama)
    return dict(ollama_cpu_s=after["cpu_s"]-before["cpu_s"], ollama_peak_bytes=after["peak_bytes"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=["off","lexical","hybrid"])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--chess", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--ollama", required=True)
    parser.add_argument("--followup", action="store_true", help="Frozen SK-04.1F study")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if (args.output/(args.arm+".jsonl")).exists():
        raise ValueError("Use a new output folder for a new experiment")
    args.study = HERE/"v2" if args.followup else HERE
    protocol = read(args.study/"protocol.json")
    cases = read(args.study/"questions.json")
    files = [HERE/f for f in ("protocol.json","questions.json","corpus.json","ky.py")]
    files += list((ROOT/"fixtures/seed").glob("*.json"))
    files += [args.chess/"backend/app/coach"/f for f in ("chat.py","context.py","ky.py","knowledge.py","linh.py")]
    meta = {"pins": {("driver/" if f.parent == HERE else "coach/" if f.parent.name=="coach" else "seed/")
                     + f.name: hashlib.sha256(f.read_bytes().replace(b"\r\n",b"\n")).hexdigest() for f in files},
            "ollama_image":docker("inspect",args.ollama,"--format","{{.Image}}")}
    build = corpus
    if args.followup:
        from .followup import build, pins
        meta["pins"] = pins(args.chess)
        meta["protocol"] = protocol["id"]
        if meta["ollama_image"] != protocol["ollama_image"]:
            raise ValueError("Incorrect Ollama image")
        lock = args.output/"pins.json"
        if not lock.exists():
            save(lock, meta["pins"])
        if read(lock) != meta["pins"]:
            raise ValueError("Study inputs changed")
    if args.arm == "off":
        meta.update(teacher(args))
    else:
        with database(build, protocol.get("chunks", 16)) as (engine, release, container):
            meta.update(release=release)
            searcher = None
            if args.arm == "hybrid":
                from .hybrid import Hybrid
                searcher = Hybrid(engine, release, protocol)
                meta["calibration"] = searcher.calibrate([lookup(c) for c in cases if c["split"]=="dev"],
                                                        [c["expected"] for c in cases if c["split"]=="dev"])
            with api(searcher) as url:
                proc = psutil.Process()
                start = time.process_time()
                before = resources(container)
                rows = measure(url, cases, args.arm, release, protocol)
                after = resources(container)
                meta.update(api_cpu_s=time.process_time()-start, rss_bytes=proc.memory_info().rss,
                            postgres_cpu_s=after["cpu_s"]-before["cpu_s"],
                            postgres_peak_bytes=after["peak_bytes"], retrieval=rows)
                save(args.output/(args.arm+".json"), meta)
                meta.update(teacher(args, url))
    save(args.output/(args.arm+".json"), meta)


if __name__ == "__main__":
    main()
