"""SK-06.9L. Local, bilingual candidate with no demo members."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

import chess

from . import sk069i, sk069k
from .acceptance import read_review
from .heldout import ROOT, digest
from .score import check

MANIFEST = Path(__file__).with_name("sk069l.json")
RESULTS = ROOT / "evaluations/results/SK069L"
SNAPSHOT = ROOT / "docs/SK069L-candidate.json"
FINAL = ROOT / "docs/SK069L-final.json"
FINAL_RESULTS = RESULTS.parent / "SK069L-final"
RUN = "1991a78c930bc075eb2fab420705c68795f950894ac8354da9f506067b3afad3"
FINAL_BANK = "287a08fe65ff05bf9f7b41ac121f68840f0bac92f0b92cf2d8f58796b361abea"
BANK = "7cb2cd69e59fd44dc9154608e5f342145f593c9095f2c26b0ed87cabbb60b744"
BASE = json.loads(sk069k.SNAPSHOT.read_bytes())["release"]
INVENTORY = ROOT / "docs/SK069L-inventory.json"
INVENTORY_HASH = "9f5abeac155f78747bc0b780b41f3d597122f56e3e68426527d7bfce299a3495"
READY = ROOT / "docs/SK069L-ready.json"
READY_BANK = "4da9f92f704f8d2d66f81f4f5e1095a1568ac51994661f58456ee6c72e57b825"
READY_RESULTS = RESULTS.parent / "SK069L-ready"
# The second build was superseded by the address correction. Keep its original filenames.
BUILDS = {
    "initial": (MANIFEST, BANK, SNAPSHOT, RESULTS),
    "second": (MANIFEST.with_name("sk069l_final.json"), FINAL_BANK, FINAL, FINAL_RESULTS),
    "ready": (MANIFEST.with_name("sk069l_ready.json"), READY_BANK, READY, READY_RESULTS),
}
RUNS = {
    "initial": RUN,
    "second": "d8ad8bb093583e7a66b65b1ffc8b93561249b03e73b275b0688dd8876e183ed8",
    "ready": "3b625f272954ddabeb6a2523ec7488fecc715e31cd50dd5bb06b63f40d364764",
}


def inventory():
    check(digest(ROOT / "docs/SK069E-release.csv") == sk069k.INVENTORY, "Inventory drift")
    return sk069i.inventory()


def members(data):
    check(data == inventory(), "Unexpected release members")
    selected = {key + "." + lang: int(row[lang + "_revision"])
                for key, row in data.items() if row["scope"] == "local"
                for lang in ("en", "vi")}
    check(len(selected) == 212 and len(data) == 107, "Wrong scope")
    return selected


def protocol(edition="initial"):
    check(digest(INVENTORY) == INVENTORY_HASH, "Changed SK-06.9L inventory")
    manifest, fingerprint, snapshot, _ = BUILDS[edition]
    check(digest(manifest) == fingerprint, "Changed SK-06.9L questions")
    study = json.loads(manifest.read_bytes())
    previous = [sk069i.MANIFEST, sk069k.MANIFEST, sk069k.REPLAY / "study.json",
                RESULTS.parent / "SK069J-regression/study.json"]
    for name, (earlier, expected, _, _) in BUILDS.items():
        if name == edition:
            break
        check(digest(earlier) == expected, "Earlier bank changed")
        previous.append(earlier)
    sk069i.validate_protocol(study, snapshot=snapshot, additional=previous)
    selected = members(inventory())
    check(study["editions"] == len(selected) and
          all(not t or t + ".en" in selected for _, t, *_ in study["pairs"]), "Out of scope")
    return study


SQL = """
SELECT json_build_object('doc',r.document_id,'revision',r.revision,'digest',r.normalized_digest,
  'source',r.source_id,'language',r.payload->>'language','concept',r.payload->>'concept_id',
  'payload',r.payload,'locator',r.locator,
  'uses',s.permitted_uses,'evidence',s.permission_evidence,'credit',s.attribution,
  'source_url',s.locator,'owner',s.owner_name,'expires',s.expires_at)
FROM releases l JOIN release_members m USING(release_id)
JOIN revisions r USING(document_id,revision) JOIN eligible_sources s USING(source_id)
JOIN chunks c USING(document_id,revision)
WHERE l.active AND l.release_id='%s' AND r.status='published' AND r.reviewed_at IS NOT NULL
  AND c.search_vector IS NOT NULL AND l.manifest->'provenance'->r.document_id->>'digest'=r.normalized_digest
  AND l.manifest->'provenance'->r.document_id->>'attribution'=s.attribution
ORDER BY r.document_id
"""


def inspect_row(row, source, docs):
    doc, lang, key = row["doc"], row["language"], row["concept"]
    check(lang in ("en","vi") and doc == key+"."+lang and key in source and doc not in docs,
          "Missing, duplicate or unknown edition")
    docs.add(doc)
    entry = source[key]
    payload = row["payload"]
    check(sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest() == row["digest"],
          "Modified payload")
    check(payload["document_id"] == doc and payload["source_id"] == row["source"]
          and payload["revision"] == row["revision"], "Payload identity changed")
    check(payload["domain"] == "chess" and row["digest"] == entry[lang+"_digest"]
          and row["revision"] == int(entry[lang+"_revision"]) and row["source"] == entry["source"],
          "Source or revision changed")
    uses = row["uses"]
    check(uses.get("storage") is True and uses.get("display") is True
          and uses.get("cloud") is False and uses.get("training") is False, "Unexpected usage grant")
    url = row["source_url"].split("#")[0]
    matches_url = (row["locator"].split("#")[0] == url if url.startswith("https://")
                   else row["locator"].startswith(url + "/"))
    check(row["owner"] and row["credit"].strip() and matches_url, "Missing provenance")
    if key.startswith("lichess.puzzle."):
        check(url == "https://database.lichess.org/lichess_db_puzzle.csv.zst"
              and row["evidence"] == "CC0 - https://database.lichess.org/", "Unexpected Lichess evidence")
    elif key.startswith("chess.wiki."):
        check("oldid=" in url and all(url in row[f] and "CC BY-SA 4.0" in row[f]
              for f in ("credit", "evidence")), "Incomplete attribution")
    else:
        check(row["evidence"] == "Demo-only" and entry["scope"] == "demo", "Unexpected demo member")


def audit_inventory(rows):
    source = inventory()
    expected = members(source)
    docs, sources, pairs = set(), {}, {}
    for row in rows:
        inspect_row(row, source, docs)
        key = row["concept"]
        info = {f: row[f] for f in ("owner","source_url","credit","uses","evidence","expires")}
        check(sources.setdefault(row["source"], info) == info, "Inconsistent rights")
        example = row["payload"]["example"]
        board = chess.Board(example["start_fen"])
        check(board.is_valid() and example["moves_uci"], "Missing valid variation")
        for move in example["moves_uci"]:
            check(not board.is_game_over(), "Move after end")
            board.push_uci(move)
        check(pairs.setdefault(key, example) == example, "Different EN and VI examples")
    check(docs == {key+"."+lang for key in source for lang in ("en","vi")}, "Incomplete inventory")
    return dict(base=BASE, candidate=protocol()["release"], sources=sources,
                scope="isolated_local_evaluation_only", official_use=False,
                checked_pairs=len(pairs), excluded=sorted(k for k in source if k+".en" not in expected),
                members=expected)


def inspect_db(container, user="skdemo", database="skdemo"):
    data = subprocess.check_output(["docker", "exec", container, "psql", "-XAt", "-v", "ON_ERROR_STOP=1",
                                    "-U", user, "-d", database, "-c", SQL % BASE], timeout=45)
    return audit_inventory([json.loads(line) for line in data.splitlines()])


def prepare_clone(container, user="postgres", database="postgres"):
    """Only for a fresh restore on a disposable PostgreSQL service with a tmpfs data directory."""
    mounts = json.loads(subprocess.check_output(["docker","inspect","--format","{{json .Mounts}}",container]))
    tmpfs = json.loads(subprocess.check_output(
        ["docker","inspect","--format","{{json .HostConfig.Tmpfs}}",container])) or {}
    path = "/var/lib/postgresql/data"
    check(path in tmpfs or any(m["Destination"] == path and m["Type"] == "tmpfs" for m in mounts),
          "Expected a disposable PostgreSQL clone")
    report = inspect_db(container, user, database)
    check(report == json.loads(INVENTORY.read_bytes()), "Inventory or rights changed")
    # Preserve the reviewed revisions, index and attribution. Only the clone's
    # active pointer and the new manifest differ from the original release.
    sql = """
    BEGIN;
    INSERT INTO releases(release_id,search_config,manifest,published_at)
    SELECT :'new',search_config,jsonb_build_object('batch','sk069l-local',
      'members',(manifest->'members') - ARRAY['chess.opening.scholars_mate.en','chess.opening.scholars_mate.vi'],
      'provenance',(manifest->'provenance') - ARRAY['chess.opening.scholars_mate.en','chess.opening.scholars_mate.vi']),now()
    FROM releases WHERE active AND release_id=:'old';
    INSERT INTO release_members(release_id,document_id,revision)
    SELECT :'new',document_id,revision FROM release_members WHERE release_id=:'old'
      AND document_id NOT IN ('chess.opening.scholars_mate.en','chess.opening.scholars_mate.vi');
    UPDATE releases SET active=false WHERE release_id=:'old';
    UPDATE releases SET active=true WHERE release_id=:'new';
    SELECT jsonb_object_agg(document_id,revision) FROM release_members WHERE release_id=:'new';
    COMMIT;
    """
    raw = subprocess.check_output(["docker","exec","-i",container,"psql","-XAtq","-U",user,"-d",database,
                                  "-v","ON_ERROR_STOP=1","-v","new="+report["candidate"],"-v","old="+BASE],
                                  input=sql.encode(),timeout=30)
    check(json.loads(raw) == report["members"], "Candidate differs from the approved selection")


def regression_checks():
    """Probe the ten partial answers plus the four parent turns in the original languages."""
    expected = {
        "shield": (["between", "king"], ["nằm giữa", "vua"]),
        "boxed": (["jumps", "intervening"], ["nhảy", "trung gian"]),
        "net": (["f6", "h6", "f7", "h5", "f5", "g5"],) * 2,
        "blocked": (["f1", "f2", "g4", "d1", "e2"],) * 2,
        "guard-last": (["yes", "h5", "h2", "g3"], ["đúng", "h5", "h2", "g3"]),
    }
    checks = []
    source = sk069k.protocol()
    editions = members(inventory())
    for family, target, _, en, vi, _ in source["pairs"]:
        if family not in expected and family not in ("guard-open", "guard-why"):
            continue
        for i, lang in enumerate(("en", "vi")):
            key, doc = family + "-" + lang, target + "." + lang
            checks.append(dict(id=key, lang=lang, question=(en, vi)[i],
                               parent=source["continue_from"].get(key),
                               chunk=f"{doc}.r{editions[doc]}.c01",
                               required=expected.get(family, ([], []))[i]))
    return checks


def release_status(failed, review):
    status = sk069k.release_check(failed, review)
    status["scope_pairs"] = {"local": len(members(inventory())) // 2}
    return status


def load(edition="ready"):
    folder = BUILDS[edition][3]
    check(edition in RUNS, "Study not yet frozen")
    data = sk069i.load(folder, bank=protocol(edition), expected_run=RUNS[edition],
                       phase="SK-06.9L")
    docs = members(inventory())
    for item in [*data[1], *data[2]]:
        check(all(hit + ".en" in docs for hit in item.get("hits", [])), "Demo hit in candidate")
    return data


def address_mismatches(study, turns):
    # Only count explicit forms in the known lead. Other phrasing is for the human grader.
    cases = sk069i.cases_for(study)
    mismatches = []
    for turn in turns:
        _, lang, expected = cases[turn["id"]]
        match = re.match(r"Thầy (?:mời|gợi ý|nhắc) (em|con)\b", turn["reply"])
        if lang == "vi" and match and match[1] != expected:
            mismatches.append(turn["id"])
    return mismatches


def audit(data, packet=None):
    result = sk069i.audit(data, packet)
    result["failed"].extend(sk069k.context_failures(result["groups"]))
    result["address_mismatches"] = address_mismatches(data[0], data[1])
    if result["address_mismatches"] and "address" not in result["failed"]:
        result["failed"].append("address")
    result.update(release_status(result["failed"], result["review"]))
    return result


def render(data):
    if data[0]["id"] == "sk069l-ready":
        return sk069i.render(data, phase="SK-06.9L", download="sk069l-grades.json")
    if data[0]["id"] == "sk069l-final":
        return sk069i.render(data, phase="SK-06.9L · Lần hai", download="sk069l-second-grades.json")
    return sk069i.render(data, phase="SK-06.9L · Lần đầu", download="sk069l-initial-grades.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edition", choices=BUILDS, default="ready")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--grades", type=Path)
    group.add_argument("--export", action="store_true")
    group.add_argument("--verify-db", help="Read-only check of the original demo container")
    args = parser.parse_args()
    try:
        if args.verify_db:
            report = inspect_db(args.verify_db)
            check(report == json.loads(INVENTORY.read_bytes()), "Drift in source or permissions")
            print(f"Checked {report['checked_pairs']} pairs. {len(report['members'])} local editions.")
            return
        data = load(args.edition)
        result = audit(data, read_review(args.grades) if args.grades else None)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    report = json.dumps(result, indent=2, ensure_ascii=False)
    if args.export:
        for name, content in (("review.html", render(data)), ("audit.json", report + "\n")):
            folder = BUILDS[args.edition][3]
            (folder.parent / (folder.name + "-" + name)).write_text(content, encoding="utf8", newline="\n")
    print(report)


if __name__ == "__main__":
    main()
