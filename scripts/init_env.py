"""Create private local settings once. Never print credentials."""
import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
template = (root / ".env.example").read_text(encoding="utf-8")
for placeholder in ("<generate-a-private-database-password>", "<generate-a-separate-random-service-token>"):
    template = template.replace(placeholder, secrets.token_hex(32))
with (root / ".env").open("x", encoding="utf-8") as output:
    output.write(template)
