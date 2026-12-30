"""Password storage for the single local reviewer account."""
from hashlib import pbkdf2_hmac
import hmac
import re
import secrets

_ROUNDS = 600_000
_PREFIX = f"pbkdf2_sha256:{_ROUNDS}:"


def _derive(password: str, salt: bytes) -> str:
    return pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ROUNDS).hex()


def hash_password(password: str) -> str:
    if not password.strip() or len(password) > 512:
        raise ValueError("Enter a nonblank password of up to 512 characters.")
    salt = secrets.token_bytes(16)
    return f"{_PREFIX}{salt.hex()}:{_derive(password, salt)}"


def verify_password(password: str, encoded: str) -> bool:
    match = re.fullmatch(_PREFIX + r"([a-f0-9]{32}):([a-f0-9]{64})", encoded)
    if not match:
        raise ValueError("Configure the admin password before starting the dashboard.")
    actual = _derive(password, bytes.fromhex(match[1]))
    return hmac.compare_digest(actual, match[2])
