"""Re-normalize cached official payloads, leaving all frozen v2 snapshots and reports intact."""

import json
from datetime import datetime
from typing import Any

import polars as pl

from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.core.universe import SYMBOLS
from equity.data.financials import financial_timeline
from equity.data.statements import normalize_statements
from equity.data.storage import SnapshotStore, sha256


def issuer_policy(settings: Settings) -> dict[str, Any]:
    """Use verified source metadata, without depending on repository report files."""
    source = SnapshotStore(settings.data_dir / "curated").current("statements", verify=True)
    metadata = json.loads((source / "manifest.json").read_text())["metadata"]
    policies = dict(metadata.get("bank_policy", {}))
    submissions: dict[int, tuple[datetime, str]] = {}
    # Older source manifests predate bank_policy metadata. Derive only from cached SEC SIC.
    if any(symbol not in policies for symbol in SYMBOLS):
        for path in (settings.data_dir / "raw/api/sec").glob("*.json"):
            raw = json.loads(path.read_text())
            payload = raw.get("payload", {})
            if "cik" in payload and payload.get("sic"):
                cik = int(payload["cik"])
                observed = datetime.fromisoformat(raw["observed_at"])
                if cik not in submissions or observed > submissions[cik][0]:
                    submissions[cik] = (observed, str(payload["sic"]))
    result = {}
    for symbol in SYMBOLS:
        company = (
            pl.scan_parquet(source / f"{symbol}.parquet")
            .select("company_id")
            .head(1)
            .collect()
            .item()
        )
        cik = int(company.removeprefix("cik:"))
        result[symbol] = {
            "cik": cik,
            "bank_policy": policies[symbol]
            if symbol in policies
            else submissions[cik][1].startswith(("60", "61", "62", "63")),
        }
    return result


def normalize_cached_financials(settings: Settings) -> dict[str, Any]:
    store = SnapshotStore(settings.data_dir / "curated")
    old = store.current("statements", verify=True)
    filings = store.current("filings", verify=True)
    coverage = issuer_policy(settings)
    previous_source = old
    try:
        previous_source = store.current("statements_v3", verify=True)
    except EquityError as exc:
        if exc.code != "dataset_unavailable":
            raise
    by_cik = {}
    observed_by_cik: dict[int, datetime] = {}
    for file in (settings.data_dir / "raw/api/sec").glob("*.json"):
        raw = json.loads(file.read_text())
        payload = raw.get("payload", {})
        if "facts" in payload and "cik" in payload:
            cik = int(payload["cik"])
            observed = datetime.fromisoformat(raw["observed_at"])
            if cik not in observed_by_cik or observed > observed_by_cik[cik]:
                by_cik[cik] = file
                observed_by_cik[cik] = observed
    report: dict[str, Any] = {
        "definition": "insurance is not net-interest bank revenue; v2 immutable sources preserved",
        "companies": {},
    }
    with (
        store.writer(
            "statements_v3", {"prior_snapshot": old.name, "version": "statements-v3"}
        ) as stage,
        store.writer(
            "financial_indicators_v3", {"version": "financial-v3", "prior_snapshot": old.name}
        ) as ratios,
    ):
        for symbol in SYMBOLS:
            details = coverage[symbol]
            path = by_cik[int(details["cik"])]
            raw = json.loads(path.read_text())
            observed = datetime.fromisoformat(raw["observed_at"])
            meta = [
                {
                    "accessionNumber": r["accession"],
                    "accepted_at": r["accepted_at"],
                    "reportDate": str(r["report_date"]) if r["report_date"] else "",
                    "primaryDocument": r["primary_document"],
                }
                for r in pl.read_parquet(filings / f"{symbol}.parquet").to_dicts()
            ]
            facts = normalize_statements(
                raw["payload"], symbol, observed, meta, bank=details["bank_policy"]
            )
            previous = pl.read_parquet(previous_source / f"{symbol}.parquet")
            if previous_source != old:
                previous = pl.concat([previous, pl.read_parquet(old / f"{symbol}.parquet")])
            # Keep recorded vintages and earliest observation times of unchanged facts.
            facts = (
                pl.concat([previous, facts])
                .sort("observed_at")
                .unique(
                    [c for c in facts.columns if c != "observed_at"],
                    keep="first",
                    maintain_order=True,
                )
            )
            facts.write_parquet(stage / f"{symbol}.parquet")
            timeline = financial_timeline(facts, bank=details["bank_policy"])
            timeline.write_parquet(ratios / f"{symbol}.parquet")
            report["companies"][symbol] = {
                "facts": facts.height,
                "raw_sha256": sha256(path),
                "source_observed_at": observed,
                "latest": timeline.tail(1).to_dicts(),
            }
    report["snapshots"] = {
        d: store.current(d).name for d in ["statements_v3", "financial_indicators_v3"]
    }
    return report
