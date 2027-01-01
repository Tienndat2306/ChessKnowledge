"""Public release readiness checks for SK-06.9P (ChessSensei + 106-pair corpus)."""
import argparse
import csv
import json
from pathlib import Path

from . import sk069l, sk069n
from .heldout import ROOT, digest
from .rehearsal import docker
from .score import check

DECISION = ROOT / "docs/SK069P-public-decision.json"
SCOPE_CSV = ROOT / "docs/SK069M-scope.csv"
PUBLIC_COMPOSE = ROOT / "integrations/chesssensei/compose.public.yaml"
CADDYFILE = ROOT / "integrations/chesssensei/Caddyfile.public.example"
GAME = Path("D:/Game/ChessSensei")


def check_public_decision():
    plan = json.loads(DECISION.read_bytes())
    check(plan["phase"] == "SK-06.9P" and plan["public_deployment_ready"] is True, "Incomplete plan")
    check(plan["public_scope_confirmed"] is True and plan["owner_confirmed_review"] is True,
          "Missing owner confirmation")
    check(plan["review_basis"] == "owner_endorsed_ai_assessment"
          and plan["blind_third_party_human_review"] is False,
          "Review provenance must stay explicit")
    ai_path = ROOT / plan["review_source"]
    check(digest(ai_path) == plan["review_source_sha256"], "SK-06.9N review file changed")
    ai = json.loads(ai_path.read_bytes())
    check(ai["run"] == sk069n.RUN == plan["review_run"], "Unexpected review run")
    report = json.loads((ROOT / "evaluations/results/SK069N-audit.json").read_bytes())
    summary = report["ai_assessment"]
    check(not report["failed"] and not summary["failed"]
          and summary["answers"] == 52 and summary["abstentions"] == 8
          and summary["language"] == 60 and summary["address"] == 60
          and summary["critical"] == 0 and summary["provider_errors"] == 0,
          "SK-06.9N assessment did not pass all gates")

    check(digest(SCOPE_CSV) == plan["inventory_sha256"], "Scope CSV changed")
    with SCOPE_CSV.open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    check(len(rows) == plan["pairs"] == 106 and plan["editions"] == 212, "Unexpected pair count")
    wiki_rows = [r for r in rows if r["license"] == "CC BY-SA 4.0"]
    lichess_rows = [r for r in rows if r["license"] == "CC0"]
    check(len(lichess_rows) == 100 and len(wiki_rows) == 6, "Unexpected license split")
    check(all(r["cloud"] == "False" and r["training"] == "False" for r in rows),
          "Cloud or training grant unexpected")
    rt = plan["permitted_runtime"]
    check(rt == dict(search_mode="lexical", model="qwen3:1.7b", cloud=False, training=False, db_read_only=True),
          "Runtime permissions drift")
    return plan


def check_public_config(config):
    services = config["services"]
    expected = {"db", "frontend", "backend", "ollama", "knowledge-db", "senseiknowledge-api"}
    check(set(services) == expected, "Unexpected services in public config")
    for name, svc in services.items():
        ports = svc.get("ports") or []
        if name == "frontend":
            check(len(ports) == 1 and ports[0].get("host_ip") == "127.0.0.1",
                  "Frontend must bind strictly to loopback behind the TLS reverse proxy")
        else:
            check(not ports, f"Public config must not expose host ports for {name}")
    for name in ("frontend", "backend"):
        check(bool(services[name].get("build")), f"{name} must build from merged ChessSensei source")
    nets = config["networks"]
    for net in ("ky", "corpus", "retrieval"):
        check(nets.get(net, {}).get("internal") is True, f"Network {net} must be internal")
    check({n for n, s in services.items() if "retrieval" in s.get("networks", {})}
          == {"backend", "senseiknowledge-api"}, "Unexpected retrieval network members")
    check({n for n, s in services.items() if "corpus" in s.get("networks", {})}
          == {"knowledge-db", "senseiknowledge-api"}, "Unexpected corpus network members")
    check({n for n, s in services.items() if "ky" in s.get("networks", {})}
          == {"backend", "ollama"}, "Unexpected ky network members")

    backend_env = services["backend"]["environment"]
    api_env = services["senseiknowledge-api"]["environment"]
    ollama_env = services["ollama"]["environment"]
    check(backend_env.get("SENSEI_KNOWLEDGE_BASE_URL") == "http://senseiknowledge-api:8091"
          and backend_env.get("SENSEI_KY_KEEP_WARM") == "1"
          and backend_env.get("SENSEI_KNOWLEDGE_TOKEN") == api_env.get("SK_READ_TOKEN"),
          "Backend retrieval configuration mismatch")
    check(api_env.get("SK_DB_USER") == "ky_reader"
          and api_env.get("PGOPTIONS") == "-c default_transaction_read_only=on"
          and api_env.get("SK_SEARCH_MODE") == "lexical",
          "Knowledge API must stay read-only lexical")
    check(ollama_env.get("OLLAMA_NO_CLOUD") == "1"
          and ollama_env.get("OLLAMA_NUM_PARALLEL") == "1"
          and ollama_env.get("OLLAMA_MAX_LOADED_MODELS") == "1",
          "Ollama local isolation flags missing")


def check_attribution_ui(chess_root=GAME):
    sources_ts = (chess_root / "frontend/src/lib/kySources.ts").read_text("utf8")
    chat_tsx = (chess_root / "frontend/src/pages/MentorChat.tsx").read_text("utf8")
    check("KY_CORPUS_SOURCES" in chat_tsx and "kyCredits" in chat_tsx,
          "MentorChat.tsx must render KY_CORPUS_SOURCES credits disclosure")
    report = json.loads(sk069l.INVENTORY.read_bytes())
    expected_urls = {
        "https://database.lichess.org/",
        "https://creativecommons.org/licenses/by-sa/4.0/",
    }
    for key, meta in report["sources"].items():
        if key.startswith(("wikipedia.", "wikibooks.")):
            expected_urls.add(meta["source_url"].split("#")[0])
    for url in expected_urls:
        check(url in sources_ts, f"Missing public attribution URL in kySources.ts: {url}")
    check("CC BY-SA 4.0" in sources_ts and "CC0 1.0" in sources_ts, "Missing license labels")


def check_caddyfile():
    text = CADDYFILE.read_text("utf8")
    for token in ("{$CHESS_PUBLIC_DOMAIN}", "Strict-Transport-Security",
                  "X-Content-Type-Options", "X-Frame-Options", "reverse_proxy 127.0.0.1:8080"):
        check(token in text, f"Missing {token} in Caddyfile.public.example")


def check_live_compose(chess_root=GAME):
    env = dict(
        POSTGRES_PASSWORD="check-game-password",
        SENSEI_KNOWLEDGE_TOKEN="check-read-token-0123456789abcdef0123456789abcdef",
        SK_DB_ADMIN_PASSWORD="check-kb-admin-password",
        SK_DB_READER_PASSWORD="check-kb-reader-password",
    )
    import os
    merged = os.environ.copy()
    merged.update(env)
    import subprocess
    raw = subprocess.check_output(
        ["docker", "compose", "-f", "compose.yaml", "-f", "compose.ky.yaml",
         "-f", str(PUBLIC_COMPOSE), "config", "--format", "json"],
        cwd=chess_root, env=merged, timeout=60,
    )
    check_public_config(json.loads(raw))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chess-root", type=Path, default=GAME)
    parser.add_argument("--compose", action="store_true",
                        help="Also resolve and validate docker compose config against ChessSensei")
    args = parser.parse_args()
    check_public_decision()
    check_caddyfile()
    if args.chess_root.exists():
        check_attribution_ui(args.chess_root)
    if args.compose:
        check_live_compose(args.chess_root)
    print("SK-06.9P public release checks passed.")


if __name__ == "__main__":
    main()
