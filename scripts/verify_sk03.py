"""Opt-in bridge check. Only run with a trusted local ChessSensei checkout."""
import argparse
from functools import partial
import os
from pathlib import Path
import subprocess
import tempfile

from verify_sk01 import ROOT, verify
from verify_sk02 import corpus_check


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chess-root", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--cached", action="store_true")
    args = parser.parse_args()
    chess = args.chess_root.resolve(strict=True)
    interpreter = args.python.resolve(strict=True)
    for path in (ROOT / "contracts/v1").glob("*.json"):
        if path.read_bytes() != (chess / "backend/tests/knowledge_v1" / path.name).read_bytes():
            raise SystemExit(f"Contract mismatch in {path.name}")

    def bridge(port, token):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("SK_", "SENSEI_"))}
        env.update(SK03_DISPOSABLE="1", SENSEI_KNOWLEDGE_ENABLED="1", SENSEI_KNOWLEDGE_TOKEN=token,
                   SENSEI_KNOWLEDGE_BASE_URL=f"http://127.0.0.1:{port}")
        subprocess.run([interpreter, "tools/check-knowledge.py"], cwd=chess, env=env,
                       timeout=90, check=True)
        subprocess.run([interpreter, ROOT / "scripts/check_ky_foundations.py"], cwd=chess, env=env,
                       timeout=45, check=True)

    with tempfile.TemporaryDirectory(prefix="sk03-") as directory:
        verify(directory, cached=args.cached, corpus_check=partial(corpus_check, bridge=bridge))
    print("SK-03 acceptance checks passed")


if __name__ == "__main__":
    main()
