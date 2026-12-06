import json
import logging
from datetime import UTC, datetime


class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        # Only static operational messages. Never serialize exceptions, request URLs or payloads.
        return json.dumps(
            {
                "at": datetime.now(UTC).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "event": record.getMessage(),
                **{
                    key: getattr(record, key)
                    for key in ("request_id", "route", "status", "duration_ms")
                    if hasattr(record, key)
                },
            }
        )


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JSONFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    for name in (
        "httpx",
        "httpcore",
        "httpx2",
        "httpcore2",
        "huggingface_hub",
        "sqlalchemy.engine",
        "yfinance",
    ):
        logging.getLogger(name).setLevel(logging.CRITICAL)
