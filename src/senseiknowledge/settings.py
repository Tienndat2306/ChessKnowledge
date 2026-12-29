import os

from sqlalchemy import URL


def secret(name: str) -> str:
    value = os.getenv(name, "")
    if (len(value) < 32 or value != value.strip() or value.startswith("<")
            or "changeme" in value.lower() or "placeholder" in value.lower()
            or len(set(value)) < 6):
        raise ValueError(f"Set a private {name} (at least 32 characters)")
    return value


def database_url() -> URL:
    return URL.create(
        "postgresql+psycopg",
        username=os.getenv("SK_DB_USER", "knowledge"),
        password=secret("SK_DB_PASSWORD"),
        host=os.getenv("SK_DB_HOST", "localhost"),
        port=int(os.getenv("SK_DB_PORT", "5432")),
        database=os.getenv("SK_DB_NAME", "senseiknowledge"),
    )
