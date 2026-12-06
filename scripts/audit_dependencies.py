"""Audit every installed third-party distribution; the unpublished application is source-reviewed."""

import importlib.metadata
import subprocess
import sys
import tempfile
from pathlib import Path


def main() -> int:
    requirements = sorted(
        f"{distribution.metadata['Name']}=={distribution.version}"
        for distribution in importlib.metadata.distributions()
        if distribution.metadata["Name"].lower().replace("_", "-") != "equity-intelligence"
    )
    with tempfile.TemporaryDirectory(prefix="equity-audit-") as directory:
        path = Path(directory) / "installed-requirements.txt"
        path.write_text("\n".join(requirements) + "\n")
        path.chmod(0o600)
        arguments = [
            sys.executable,
            "-m",
            "pip_audit",
            "--disable-pip",
            "--no-deps",
            "--strict",
            "-r",
            str(path),
        ]
        if len(sys.argv) > 1:
            arguments += ["--format=json", "--output", sys.argv[1]]
        print(
            f"Auditing {len(requirements)} installed third-party distributions; unpublished application covered by source checks.",
            flush=True,
        )
        return subprocess.run(arguments, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
