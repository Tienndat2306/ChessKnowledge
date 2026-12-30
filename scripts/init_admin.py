"""Set or rotate the local dashboard password without command-line secrets."""
from getpass import getpass
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from senseiknowledge.admin_password import hash_password


def prompt_hash(settings):
    if not sys.stdin.isatty():
        raise SystemExit("Set your password from an interactive terminal.")
    password = getpass("New password for Admin: ")
    if password != getpass("Confirm password: "):
        raise SystemExit("Passwords differ. No change.")
    if password in (settings.get("SK_DB_PASSWORD"), settings.get("SK_READ_TOKEN")):
        raise SystemExit("Choose a separate dashboard password.")
    try:
        return hash_password(password)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None


def main():
    from dotenv import dotenv_values, set_key

    path = ROOT / ".env"
    if not path.is_file():
        raise SystemExit("Run scripts/init_env.py first.")
    encoded = prompt_hash(dotenv_values(path))
    set_key(path, "SK_ADMIN_PASSWORD_HASH", encoded, quote_mode="never")
    print("Password updated. Recreate knowledge-admin to apply it.")


if __name__ == "__main__":
    main()
