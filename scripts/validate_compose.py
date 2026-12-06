"""Structural configuration checks; this does not claim a Docker build or running-container test."""

from pathlib import Path

import yaml

from equity.data.storage import atomic_json

config = yaml.safe_load(Path("compose.yaml").read_text())
assert {"db", "api", "migrate", "worker"} <= config["services"].keys()
assert config["services"]["api"]["ports"] == ["127.0.0.1:8000:8000"]
assert config["services"]["db"]["ports"] == ["127.0.0.1:5432:5432"]
assert config["services"]["api"]["read_only"] is True
assert ":ro" in config["services"]["api"]["volumes"][0]
assert "${POSTGRES_PASSWORD:?" in config["services"]["db"]["environment"]["POSTGRES_PASSWORD"]
atomic_json(
    Path("docs/reports/compose-structural-check.json"),
    {
        "yaml_parse": "passed",
        "loopback_ports": "passed",
        "api_data_read_only": "passed",
        "secrets_required": "passed",
        "docker_build": "not executed; Docker CLI/runtime unavailable",
        "compose_runtime": "not executed; Docker CLI/runtime unavailable",
    },
)
print("Compose YAML structural assertions passed; no container/runtime claim.")
