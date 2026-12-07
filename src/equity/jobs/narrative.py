"""Bounded free official-source document candidates for independent review."""

import hashlib
import re
import time
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import polars as pl

from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.data.storage import SnapshotStore, atomic_json
from equity.jobs.pipelines import raw_json
from equity.ml.narrative import classify_document, reviewed_accuracy
from equity.providers.http import Budget

HOSTS = {
    "www.sec.gov",
    "www.apple.com",
    "www.unitedhealthgroup.com",
    "www.justice.gov",
    "nvidianews.nvidia.com",
}


class TextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.hidden = 0
        self.main_depth = 0
        self.main_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("main", "article"):
            self.main_depth += 1
        if tag in ("script", "style"):
            self.hidden += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in ("main", "article"):
            self.main_depth = max(0, self.main_depth - 1)
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)
            if self.main_depth:
                self.main_parts.append(data)


def official_text(settings: Settings, url: str) -> tuple[str, str, bytes]:
    budget = Budget(settings.state_dir / "provider-budgets.sqlite")
    with httpx.Client(timeout=30, follow_redirects=False) as client:
        for _ in range(4):
            parsed = urlsplit(url)
            if (
                parsed.scheme != "https"
                or parsed.hostname not in HOSTS
                or parsed.username
                or parsed.query
            ):
                raise ValueError("Official source URL not allowlisted")
            delay = budget.consume(
                "sec" if parsed.hostname == "www.sec.gov" else "official_documents",
                5000 if parsed.hostname == "www.sec.gov" else 40,
                0.4 if parsed.hostname == "www.sec.gov" else 1.0,
            )
            if delay:
                time.sleep(delay)
            header = (
                settings.sec_user_agent
                if parsed.hostname == "www.sec.gov"
                else "MarketMindResearch/0.1"
            )
            try:
                with client.stream("GET", url, headers={"User-Agent": header}) as response:
                    if response.status_code in [301, 302, 307, 308]:
                        from urllib.parse import urljoin

                        url = urljoin(url, response.headers.get("location", ""))
                        continue
                    if response.status_code != 200:
                        raise EquityError(
                            "official_source_unavailable",
                            f"Official source HTTP {response.status_code}",
                            503,
                        )
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        body.extend(chunk)
                        if len(body) > 2 * 1024 * 1024:
                            raise EquityError(
                                "document_limit", "Official document exceeds 2 MiB", 503
                            )
            except httpx.TransportError:
                raise EquityError(
                    "official_source_unavailable", "Official source network failure", 503
                ) from None
            parser = TextParser()
            parser.feed(bytes(body).decode("utf-8", errors="replace"))
            text = re.sub(r"\s+", " ", " ".join(parser.main_parts or parser.parts)).strip()
            if len(text) < 200 or text.startswith("News Archive | NVIDIA"):
                raise EquityError(
                    "official_content_unavailable",
                    "Response is empty, archived navigation or a non-article page",
                    503,
                )
            return text, hashlib.sha256(body).hexdigest(), bytes(body)
    raise EquityError("official_source_unavailable", "Official source redirect limit", 503)


def collect_narratives(settings: Settings) -> dict[str, Any]:
    sources = [
        (
            "AAPL",
            "https://www.apple.com/newsroom/2024/09/apple-debuts-iphone-16-pro-and-iphone-16-pro-max/",
        ),
        (
            "NVDA",
            "https://nvidianews.nvidia.com/news/nvidia-blackwell-platform-arrives-to-power-a-new-era-of-computing/",
        ),
        (
            "AAPL",
            "https://www.apple.com/newsroom/2024/08/apple-announces-chief-financial-officer-transition/",
        ),
        (
            "UNH",
            "https://www.unitedhealthgroup.com/newsroom/2025/2025-05-13-uhg-announces-leadership-transition.html",
        ),
        (
            "AAPL",
            "https://www.justice.gov/archives/opa/pr/justice-department-sues-apple-monopolizing-smartphone-markets",
        ),
        (
            "NVDA",
            "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000078/nvda-20260902.htm",
        ),
    ]
    records, corpus, blocked = [], [], []
    for symbol, url in sources:
        try:
            text, digest, original_body = official_text(settings, url)
        except EquityError as exc:
            blocked.append({"source_url": url, "reason": exc.code})
            continue
        path = raw_json(
            settings,
            "official_documents",
            {
                "text": text,
                "body_sha256": digest,
                "body_base64": __import__("base64").b64encode(original_body).decode(),
            },
            {
                "source_url": url,
                "symbol": symbol,
                "kind": "official_narrative",
                "observed_at": datetime.now(UTC),
            },
        )
        candidates = classify_document(text, symbol, url, digest)
        for row in candidates:
            row.update(available_at=datetime.now(UTC), observed_at=datetime.now(UTC), raw_file=path)
        records.extend(candidates)
        # No prose is self-labeled as independent human ground truth.
        corpus.append(
            {
                "symbol": symbol,
                "source_url": url,
                "source_sha256": digest,
                "predicted_labels": [r["event_type"] for r in candidates],
                "labels": None,
                "human_reviewed": False,
                "reviewer": None,
                "observed_at": str(datetime.now(UTC)),
            }
        )
    store = SnapshotStore(settings.data_dir / "curated")
    if records:
        with store.writer(
            "narrative_events",
            {
                "version": "narrative-rules-v3",
                "independent_review": "pending",
                "source_dates_not_used_as_historical_observed_at": True,
            },
        ) as stage:
            pl.DataFrame(records, schema_overrides={"severity": pl.Float64}).write_parquet(
                stage / "candidates.parquet"
            )
    report = {
        "documents": len(corpus),
        "candidates": len(records),
        "blocked": blocked,
        "review_corpus": corpus,
        "classification_evaluation": reviewed_accuracy(corpus),
        "limitations": [
            "Official source wording does not make rules independently verified narrative meaning",
            "Acquisition agreements distinguished from closed acquisitions; lawsuits are allegations, not findings of guilt",
            "No earnings surprise without timestamped pre-announcement consensus",
            "No severity or causal return claims",
            "Small convenience review packet; independent human labels remain required",
        ],
    }
    atomic_json(Path("docs/reports/narrative-events-v3.json"), report)
    return report
