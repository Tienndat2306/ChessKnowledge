"""Frozen SK-06.9I evaluation. The candidate, prompts and gates precede any answers."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess

import chess

from .acceptance import breakdown, read_review, verify_example
from .heldout import ROOT, digest, validate_rows
from .score import LABELS, cases_for, check, mark, measure, rows

MANIFEST = Path(__file__).with_name("sk069i.json")
RESULTS = ROOT / "evaluations/results/SK069I"
SNAPSHOT = ROOT / "docs/SK069H-snapshot.json"
BANK = "8c958b2eb28c4b677f5cfda14a2dd577c595a6889e83229f8c263b43dfb8b00a"
RUN = "f90b267a8fa74cfbc0149fa866b4715721c4651f324cf639698322bf74199fdf"


def inventory():
    with (ROOT / "docs/SK069E-release.csv").open(encoding="utf8") as stream:
        return {r["concept"]: r for r in csv.DictReader(stream) if r["active_editions"] == "2"}


def validate_protocol(study, *, snapshot=SNAPSHOT, additional=(), reuse_retrieval_ids=False):
    pins = json.loads(snapshot.read_bytes())
    baseline = json.loads(MANIFEST.with_name("sk069f.json").read_bytes())
    check(all(study[k] == v for k, v in pins.items()), "Snapshot changed")
    check(study["arms"] == ["lexical"] and study["candidate"] == "lexical", "Candidate changed")
    check(all(study[k] == baseline[k] for k in ("gates", "model", "digest", "ollama")), "Protocol changed")
    check(list(study["groups"].values()) == [12, 16, 10, 8, 10, 4], "Wrong groups")
    cases, active = cases_for(study), inventory()
    check(len(cases) == 60 and len(study["pairs"]) == 30, "Wrong number of turns")
    questions = set()
    previous = [MANIFEST.with_name(name) for name in ("study.json", "heldout_questions.json", "sk069f.json")]
    retrieval = [ROOT / "evaluations/sk066/questions.json", ROOT / "evaluations/sk067/protocol.json"]
    # Later regression runs may legitimately reuse this bank.
    previous += [ROOT / "evaluations/results" / name / "study.json"
                 for name in ("ky_heldout", "ky_heldout_2", "ky_sk069e",
                              "ky_sk069e_replay1", "ky_sk069e_replay2", "SK069H-regression")]
    dialogue = " ".join(p.read_text("utf8") for p in [*previous, *additional])
    prior = dialogue + " " + " ".join(p.read_text("utf8") for p in retrieval)
    prior_ids = dialogue if reuse_retrieval_ids else prior
    for i, (family, target, who, en, vi, rubric) in enumerate(study["pairs"]):
        check(who in ("con", "em") and rubric.strip(), "Missing address or rubric")
        check((target is None) == (19 <= i < 23), "Wrong gap assignment")
        if target:
            check(target in active, "Unpublished target")
            code = active[target]["puzzle"]
            if code:
                check(code not in prior_ids and target not in prior_ids, "Previously tested puzzle")
        for text in (en, vi):
            check(text.strip() and text not in prior and text not in questions, "Repeated prompt")
            questions.add(text)
    links = study["continue_from"]
    keys = list(cases)
    check(len(links) == len(set(links.values())) == 8, "Expected eight follow-ups")
    for key, parent in links.items():
        check(key in cases and parent in cases and 46 <= keys.index(parent) < keys.index(key)
              and cases[key][0] == cases[parent][0], "Invalid thread")
        check((keys.index(key) >= 58) == (cases[key][1] != cases[parent][1]), "Wrong switch")


def protocol():
    check(digest(MANIFEST) == BANK, "Changed SK-06.9I protocol")
    study = json.loads(MANIFEST.read_bytes())
    validate_protocol(study)
    return study


def validate_threads(study, turns):
    depth = {}
    for row in turns:
        key = row["id"]
        parent = study["continue_from"].get(key)
        depth[key] = depth[parent] + 1 if parent else 1
        check(row["previous"] == parent and row["turn"] == depth[key]
              and row["ui"] == (parent or key)[-2:], "Broken conversation history")


def unpack(packet, run, keys):
    check(isinstance(packet, dict) and set(packet) == {"run", "lexical", "reviewer", "independent"}
          and packet["run"] == run, "Wrong review packet")
    check(packet["independent"] is True and isinstance(packet["reviewer"], str)
          and 0 < len(packet["reviewer"].strip()) <= 80, "Independent reader required")
    grades = packet["lexical"]
    check(isinstance(grades, dict) and set(grades) == set(keys), "Incomplete grades")
    flags = ("address", "language", "critical")
    for g in grades.values():
        check(isinstance(g, dict) and isinstance(g.get("sha256"), str)
              and isinstance(g.get("label"), str) and g["label"] in LABELS
              and all(type(g.get(k)) is bool for k in flags), "Invalid grade")
    return grades


def extract_examples(container, *, study=None, folder=RESULTS, user="skdemo"):
    """Export only the public variations and credits of the expected targets."""
    study, active = protocol() if study is None else study, inventory()
    targets = {target for _, target, *_ in study["pairs"] if target}
    sql = """
        SELECT json_build_array(l.release_id, r.document_id, r.revision, r.normalized_digest,
                                r.payload->'example', s.attribution)
        FROM releases l JOIN release_members m USING(release_id)
        JOIN revisions r USING(document_id, revision)
        JOIN eligible_sources s USING(source_id)
        WHERE l.active AND r.status='published' ORDER BY r.document_id
    """
    raw = subprocess.check_output(["docker", "exec", container, "psql", "-XAt", "-v",
                                   "ON_ERROR_STOP=1", "-U", user, "-c", sql], timeout=30)
    examples = {}
    for line in raw.splitlines():
        release, doc, revision, fingerprint, item, source = json.loads(line)
        target, lang = doc.rsplit(".", 1)
        if target not in targets:
            continue
        check(release == study["release"] and fingerprint == active[target][lang + "_digest"]
              and revision == int(active[target][lang + "_revision"]), "Unexpected edition")
        board = chess.Board(item["start_fen"])
        moves = item["moves_uci"]
        example = dict(fen=item["start_fen"], moves=moves, source=source,
                       san=[])
        for uci in moves:
            move = board.parse_uci(uci)
            example["san"].append(board.san(move))
            board.push(move)
        verify_example(example)
        examples[doc] = example
    check(set(examples) == {t + "." + lang for t in targets for lang in ("en", "vi")}, "Missing example")
    with (folder / "examples.json").open("x", encoding="utf8", newline="\n") as out:
        json.dump(examples, out, indent=2, ensure_ascii=False)


def cards(study, turns, examples):
    questions = {family + "-" + lang: (question, rubric)
                 for family, _, _, en, vi, rubric in study["pairs"]
                 for lang, question in (("en", en), ("vi", vi))}
    cases = cases_for(study)
    history, output = {}, []
    for row in turns:
        key = row["id"]
        target, lang, who = cases[key]
        question, rubric = questions[key]
        prior = history[row["previous"]] if row["previous"] else []
        reply = row["reply"]
        history[key] = prior + [dict(id=key, question=question, reply=reply)]
        output.append(dict(id=key, lang=lang, who=who, question=question, reply=reply,
                           sha256=sha256(reply.encode()).hexdigest(), target=target,
                           example=examples.get(f"{target}.{lang}"), refs=row["refs"],
                           rubric=rubric, context=prior))
    return output


def load(folder=RESULTS, *, bank=None, expected_run=RUN, phase="SK-06.9I", evidence=None):
    if bank is None:
        bank = protocol()
    manifest = folder / "study.json"
    check(json.loads(manifest.read_bytes()) == bank, "Study differs from frozen bank")
    turns, probes = [rows(folder, "lexical", suffix, study=bank, digest=digest(manifest))
                     for suffix in ("", "-direct")]
    validate_threads(bank, turns)
    validate_rows(bank, turns, probes, "SK069E")
    evidence = evidence or folder / "examples.json"
    examples = json.loads(evidence.read_bytes())
    check(set(examples) == {f"{target}.{lang}" for target, lang, _ in cases_for(bank).values() if target},
          "Missing bilingual evidence")
    for item in examples.values():
        verify_example(item)
    files = (manifest, folder / "lexical-direct.jsonl", folder / "lexical.jsonl", evidence)
    run = sha256("".join(digest(path) for path in files).encode()).hexdigest()
    check(run == expected_run, f"Changed {phase} manifest, turns, probes or evidence")
    return bank, turns, probes, examples, run


def summarize_group(items, cases, grades):
    result = {}
    for row in items:
        key = row["id"]
        target = cases[key][0]
        status = mark(row, grades[key] if grades else None, cases)
        if target:
            metric = "cited" if status["cited"] else "missing_target"
        else:
            metric = "gap_with_reference" if row["refs"] else "gap_without_reference"
        result[metric] = result.get(metric, 0) + 1
        if grades and status["pass_turn"]:
            result["passed"] = result.get("passed", 0) + 1
    return {"turns": len(items), **result}


def audit(data, packet=None):
    study, turns, probes, _, run = data
    cases = cases_for(study)
    grades = unpack(packet, run, cases) if packet is not None else None
    stats = measure(turns, probes, study, grades)
    groups = {}
    start = 0
    for name, size in study["groups"].items():
        groups[name] = summarize_group(turns[start:start+size], cases, grades)
        start += size
    follow = [r for r in turns if r["previous"] and r["previous"][-2:] == r["id"][-2:]]
    groups["implicit_follow_ups"] = summarize_group(follow, cases, grades)
    standalone = [r for r in turns if not r["previous"] and cases[r["id"]][0]]
    groups["standalone_with_target"] = summarize_group(standalone, cases, grades)
    groups["language_changes"] = summarize_group([r for r in turns if r["ui"] != cases[r["id"]][1]],
                                                cases, grades)
    stats["direct_misses"] = [r["id"] for r in probes if cases[r["id"]][0]
                              and cases[r["id"]][0] not in r["hits"]]
    stats["missing_lookup"] = [r["id"] for r in turns if cases[r["id"]][0] and "lookup" not in r]
    stats["response_language_metadata"] = sum(r["language"] == cases[r["id"]][1] for r in turns)
    stats["provider_error_turns"] = {r["id"]: r["provider_error"] for r in turns if "provider_error" in r}
    stats["missing_target"] = [r["id"] for r in turns if cases[r["id"]][0]
                               and not mark(r, None, cases)["cited"]]
    stats["gaps_with_references"] = [r["id"] for r in turns if not cases[r["id"]][0] and r["refs"]]
    if grades:
        stats["failed_turns"] = [r["id"] for r in turns if not mark(r, grades[r["id"]], cases)["pass_turn"]]
    decision = "requires_release_decision" if grades and not stats["failed"] else "keep_disabled"
    return dict(arm="lexical", run=run, release=study["release"], review="graded" if grades else "pending",
                decision=decision, groups=groups, breakdown=breakdown(turns, study), **stats)


def render(data, *, phase="SK-06.9I", download="sk069i-grades.json"):
    study, turns, _, examples, run = data
    packet = dict(run=run, cases=cards(study, turns, examples))
    template = MANIFEST.with_name("sk069i_review.html").read_text("utf8")
    encoded = json.dumps(packet, ensure_ascii=False, indent=1).replace("<", "\\u003c")
    return (template.replace("{{PHASE}}", phase).replace("{{DOWNLOAD}}", download)
            .replace("{{PACKET}}", encoded))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--grades", type=Path, help="An independent sk069i-grades.json file")
    group.add_argument("--export", action="store_true", help="Rebuild the ungraded offline form and audit")
    group.add_argument("--examples-from", help="Demo PostgreSQL container for the evidence snapshot")
    args = parser.parse_args()
    if args.examples_from:
        extract_examples(args.examples_from)
        return
    try:
        data = load()
        result = audit(data, read_review(args.grades) if args.grades else None)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    report = json.dumps(result, indent=2, ensure_ascii=False)
    if args.export:
        html = render(data)
        for name, content in (("review.html", html), ("audit.json", report + "\n")):
            (RESULTS.parent / ("SK069I-" + name)).write_text(content, encoding="utf8", newline="\n")
    print(report)


if __name__ == "__main__":
    main()
