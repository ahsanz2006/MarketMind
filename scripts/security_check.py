"""Check configured local secrets against publishable files; never print secret values."""

import re
import subprocess
from pathlib import Path

from sqlalchemy.engine import make_url

from equity.core.config import Settings

settings = Settings()
values = [
    settings.api_token.get_secret_value(),
    settings.finnhub_api_key.get_secret_value(),
    settings.fred_api_key.get_secret_value(),
]

password = make_url(settings.database_url.get_secret_value()).password
if password:
    values.append(password)
values += re.findall(r"[A-Za-z0-9_.+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", settings.sec_user_agent)
values = [value.encode() for value in values if len(value) >= 8]
files = subprocess.check_output(
    ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"]
).split(b"\0")
scanned, matches = 0, []
for encoded in files:
    if not encoded:
        continue
    path = Path(encoded.decode())
    if not path.is_file() or path.is_symlink():
        continue
    body = path.read_bytes()
    scanned += 1
    if any(value in body for value in values):
        matches.append(str(path))
if matches:
    raise SystemExit("Configured secret/contact found in publishable files: " + ", ".join(matches))
for name in (
    ".env",
    "var/backups/example.dump.fernet",
    "Data/raw/news/example.csv",
    ".venv/example",
):
    result = subprocess.run(["git", "check-ignore", "-q", name])
    if result.returncode:
        raise SystemExit("Required exclusion missing: " + name)
print(
    f"Configured-secret/contact scan passed across {scanned} publishable files; required exclusions passed. This is not a general secret-audit guarantee."
)
