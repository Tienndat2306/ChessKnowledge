import argparse
import json
from pathlib import Path

from dotenv import load_dotenv

from senseiknowledge.api import create_app


def main():
    parser = argparse.ArgumentParser(description="SenseiKnowledge maintenance")
    parser.add_argument("command", choices=["openapi"])
    parser.parse_args()
    load_dotenv(Path(".env"))
    spec = json.dumps(create_app().openapi(), ensure_ascii=False, indent=2, sort_keys=True)
    Path("contracts/v1/openapi.json").write_text(spec + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
