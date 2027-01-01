"""Backup, restore and prepare the 106-pair release in disposable PostgreSQL."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
import re
import secrets
import subprocess
import time

from . import sk069l
from .heldout import ROOT
from .rehearsal import docker
from .score import check

BACKUPS = ROOT / "data/sk069n/backups"
PINS = json.loads((ROOT / "docs/SK069N-snapshot.json").read_bytes())
PG = "postgres:16.11-bookworm"


def sql(cid, stmt, user="postgres", db="postgres"):
    return docker("exec", "-i", cid, "psql", "-XAtq", "-v", "ON_ERROR_STOP=1",
                  "-U", user, "-d", db, input=stmt.encode()).decode().strip()


def ready(cid, user, db):
    for _ in range(60):
        try:
            docker("exec", cid, "pg_isready", "-h", "127.0.0.1", "-U", user, "-d", db)
            return
        except subprocess.CalledProcessError:
            time.sleep(1)
    raise TimeoutError("PostgreSQL")


def fingerprint(cid, user="postgres", db="postgres"):
    data = sql(cid, r"""
    SET default_transaction_read_only=on;
    SELECT table_name,column_name,data_type FROM information_schema.columns
    WHERE table_schema='public' ORDER BY table_name,ordinal_position;
    SELECT format('SELECT %L,count(*),md5(string_agg(h, '''' ORDER BY h)) FROM
        (SELECT md5(to_jsonb(t)::text) h FROM public.%I t) s',tablename,tablename)
        FROM pg_tables WHERE schemaname='public' ORDER BY tablename
    \gexec
    SELECT sequencename,last_value FROM pg_sequences WHERE schemaname='public' ORDER BY sequencename;
    """, user, db)
    check(data, "No database objects")
    return sha256(data.encode()).hexdigest()


def dump(cid, user="postgres", db="postgres"):
    return docker("exec", cid, "pg_dump", "-Fc", "--no-owner", "--no-acl",
                  "-U", user, "-d", db, timeout=150)


def restore(cid, data, user="postgres", db="postgres"):
    check(sql(cid, "SELECT count(*) FROM pg_tables WHERE schemaname='public'", user, db)
          == "0", "Restore needs an empty database")
    docker("exec", "-i", cid, "pg_restore", "--exit-on-error", "--single-transaction",
           "-U", user, "-d", db, "--no-owner", "--no-acl", input=data, timeout=180)


@contextmanager
def restored(data):
    cid = docker("run", "--rm", "--pull=never", "-d", "--network=none", "--tmpfs",
                 "/var/lib/postgresql/data", "-e", "POSTGRES_PASSWORD", PG,
                 env=dict(os.environ, POSTGRES_PASSWORD=secrets.token_hex(32))).decode().strip()
    try:
        ready(cid, "postgres", "postgres")
        restore(cid, data)
        yield cid
    finally:
        docker("stop", "-t", "5", cid)


def verify_release(cid, user="postgres", db="postgres", *, release=None):
    inventory = json.loads(sk069l.INVENTORY.read_bytes())
    release = release or PINS["release"]
    check(re.fullmatch("lex-[0-9a-f]{32}", release), "Invalid release ID")
    rows = [json.loads(s) for s in sql(cid, sk069l.SQL % release, user, db).splitlines()]
    source, seen = sk069l.inventory(), set()
    for row in rows:
        sk069l.inspect_row(row, source, seen)
        fields = inventory["sources"][row["source"]]
        check(all(row[k] == v for k,v in fields.items()), "Source permissions changed")
    check(len(rows) == 212 and seen == set(inventory["members"]), "Wrong release scope")
    return rows


def prepare(cid):
    sk069l.prepare_clone(cid)
    decision = json.loads((ROOT / "docs/SK069N-decision.json").read_bytes())
    check(decision["owner_confirmed_usage_pairs"] == 106 and not decision["player_rollout_authorized"],
          "Unexpected scope")
    release = PINS["release"]
    check(re.fullmatch("lex-[0-9a-f]{32}", release), "Invalid release ID")
    sql(cid, f"""
    BEGIN;
    INSERT INTO releases(release_id,search_config,manifest,published_at)
      SELECT '{release}',search_config,manifest || '{{"batch":"sk069n","scope":"personal_trial"}}'::jsonb,now()
      FROM releases WHERE active;
    INSERT INTO release_members SELECT '{release}',document_id,revision FROM release_members
      JOIN releases USING(release_id) WHERE active;
    UPDATE releases SET active=false WHERE active;
    UPDATE releases SET active=true WHERE release_id='{release}';
    COMMIT;
    """)
    verify_release(cid)


def verified_dump(name):
    metadata = json.loads((BACKUPS / "checks.json").read_bytes())[name]
    data = (BACKUPS / (name + ".dump")).read_bytes()
    check(sha256(data).hexdigest() == metadata["sha256"], "Backup checksum mismatch")
    return data


def backup():
    BACKUPS.mkdir(parents=True, exist_ok=False)
    report = {}
    for name, container, user, db in [
        ("trial", "sk069g-db-1", "chess", "chesssensei"),
        ("demo", "sk06demo143c62bceebb7e06-knowledge-db-1", "skdemo", "skdemo")]:
        check(docker("inspect", "--format", "{{.State.Status}} {{json .HostConfig.PortBindings}}",
                     container).strip() == b"exited {}", "Expected a stopped private database")
        docker("start", container)
        try:
            ready(container, user, db)
            expected = fingerprint(container, user, db)
            path = BACKUPS / (name + ".dump")
            path.write_bytes(dump(container, user, db))
        finally:
            docker("stop", container)
        with restored(path.read_bytes()) as clone:
            check(fingerprint(clone) == expected, "Restore differs from " + name)
            report[name] = dict(sha256=sha256(path.read_bytes()).hexdigest(), fingerprint=expected)
            print(name, "restore verified", flush=True)
            if name == "demo":
                prepare(clone)
                release = BACKUPS / "release.dump"
                release.write_bytes(dump(clone))
                expected = fingerprint(clone)
    with restored(release.read_bytes()) as clone:
        verify_release(clone)
        check(fingerprint(clone) == expected, "Release restore differs")
        report["release"] = dict(sha256=sha256(release.read_bytes()).hexdigest(), fingerprint=expected)
    (BACKUPS / "checks.json").write_text(json.dumps(report, indent=2))
    print("106-pair release restored and verified", PINS["release"])


if __name__ == "__main__":
    backup()
