"""Generate local credentials once. Never print secrets or overwrite an existing configuration."""

import os
import secrets
from pathlib import Path

path = Path(".env")
password = secrets.token_hex(24)
token = secrets.token_urlsafe(48)
content = Path(".env.example").read_text()
content = content.replace("POSTGRES_PASSWORD=\n", f"POSTGRES_PASSWORD={password}\n")
content = content.replace("EQUITY_API_TOKEN=\n", f"EQUITY_API_TOKEN={token}\n")
content = content.replace(
    "postgresql+psycopg://equity@127.0.0.1:5432/equity",
    f"postgresql+psycopg://equity:{password}@127.0.0.1:5432/equity",
)
content = content.replace("EQUITY_WORKER_UID=10001", f"EQUITY_WORKER_UID={os.getuid()}")
content = content.replace("EQUITY_WORKER_GID=10001", f"EQUITY_WORKER_GID={os.getgid()}")
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as stream:
    stream.write(content)
for name in ("Data/curated", "Data/models", "var"):
    Path(name).mkdir(parents=True, exist_ok=True)
print("Created private .env; configure provider credentials locally when needed.")
