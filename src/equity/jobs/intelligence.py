"""Bounded source-backed statement collection; original source files are never overwritten."""

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import polars as pl

from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.data.fundamentals import normalize_facts
from equity.data.statements import filing_rows, normalize_statements, reconciled_quarters
from equity.data.storage import SnapshotStore, atomic_json
from equity.jobs.pipelines import raw_json
from equity.providers.adapters import Adapters


def collect_statements(settings: Settings, symbols: list[str]) -> dict[str, Any]:
    adapter = Adapters(settings)
    mapping = adapter.ticker_map()
    store = SnapshotStore(settings.data_dir / "curated")
    report: dict[str, Any] = {
        "collected_at": datetime.now(UTC),
        "symbols": {},
        "first_release_basis": "First available SEC filing, not independently established issuer IR release",
        "survivor_selected": True,
    }
    metadata: dict[str, Any] = {
        "source": "SEC Company Facts and submissions",
        "symbols": symbols,
        "raw_files": [],
        "proxy_availability": False,
        "historical_start": "2008-01-01",
        "historical_files": {},
    }
    prior = {}
    for name in ("statements", "filings", "fundamentals", "quarters"):
        try:
            prior[name] = store.current(name, verify=True)
        except EquityError as exc:
            if exc.code != "dataset_unavailable":
                raise
    prior_meta = (
        json.loads((prior["filings"] / "manifest.json").read_text())["metadata"]
        if "filings" in prior
        else {}
    )
    # One issuer at a time; writer contexts promote only after the entire requested set succeeds.
    with (
        store.writer("statements", metadata) as statements,
        store.writer("filings", metadata) as filings,
        store.writer("fundamentals", metadata) as fundamentals,
        store.writer("quarters", metadata) as quarters,
    ):
        for symbol in symbols:
            cik = mapping.get(symbol)
            if cik is None:
                raise ValueError(f"No SEC CIK mapping for {symbol}")
            payload = adapter.sec(cik)
            submissions = adapter.sec(cik, submissions=True)
            if int(payload["cik"]) != cik or int(submissions["cik"]) != cik:
                raise ValueError("SEC company identifier mismatch")
            historical: list[dict[str, Any]] = []
            links = [
                link
                for link in submissions.get("filings", {}).get("files", [])
                if link.get("filingTo", "9999-12-31") >= "2008-01-01"
            ]
            if len(links) > 1000:
                raise ValueError("Historical filing pagination exceeds bounded issuer budget")
            seen = prior_meta.get("historical_files", {}).get(symbol, [])
            for link in links:
                if link["name"] in seen:
                    continue
                data = adapter.sec_history(link["name"])
                historical.extend(
                    row
                    for row in filing_rows({"filings": {"recent": data}})
                    if row.get("form") in ("10-Q", "10-K", "10-Q/A", "10-K/A", "8-K", "8-K/A")
                )
                metadata["raw_files"].append(
                    raw_json(
                        settings,
                        "sec",
                        data,
                        {"symbol": symbol, "kind": "historical_submissions", "file": link["name"]},
                    )
                )
            observed = datetime.now(UTC)
            metadata["raw_files"].extend(
                [
                    raw_json(settings, "sec", payload, {"symbol": symbol, "kind": "companyfacts"}),
                    raw_json(
                        settings, "sec", submissions, {"symbol": symbol, "kind": "submissions"}
                    ),
                ]
            )
            rows = [
                row
                for row in filing_rows(submissions)
                if row.get("form") in ("10-Q", "10-K", "10-Q/A", "10-K/A", "8-K", "8-K/A")
            ] + historical
            metadata["historical_files"][symbol] = [link["name"] for link in links]
            if "filings" in prior and (prior["filings"] / f"{symbol}.parquet").exists():
                old = pl.read_parquet(prior["filings"] / f"{symbol}.parquet")
                rows.extend(
                    {
                        "accessionNumber": r["accession"],
                        "form": r["form"],
                        "filingDate": r["filed"],
                        "reportDate": r["report_date"],
                        "accepted_at": r["accepted_at"],
                        "primaryDocument": r["primary_document"],
                        "items": r["items"],
                    }
                    for r in old.iter_rows(named=True)
                )
            rows = list({row["accessionNumber"]: row for row in reversed(rows)}.values())
            accepted = {
                row["accessionNumber"]: row["accepted_at"]
                for row in rows
                if row.get("accepted_at") is not None
            }
            bank = str(submissions.get("sic", "")).startswith(("60", "61", "62", "63"))
            metadata.setdefault("bank_policy", {})[symbol] = bank
            facts = normalize_statements(payload, symbol, observed, rows, bank=bank)
            if "statements" in prior and (prior["statements"] / f"{symbol}.parquet").exists():
                old_facts = pl.read_parquet(prior["statements"] / f"{symbol}.parquet")
                if bank and "RevenuesNetOfInterestExpense" in payload.get("facts", {}).get(
                    "us-gaap", {}
                ):
                    old_facts = old_facts.with_columns(
                        pl.when(
                            (pl.col("metric") == "revenue")
                            & (pl.col("concept") != "RevenuesNetOfInterestExpense")
                        )
                        .then(pl.lit("excluded_legacy_revenue_definition"))
                        .otherwise(pl.col("metric"))
                        .alias("metric")
                    )
                facts = pl.concat([old_facts, facts]).unique(
                    [c for c in facts.columns if c != "observed_at"],
                    keep="first",
                    maintain_order=True,
                )
            if facts.height > settings.max_train_rows:
                raise ValueError("Issuer facts exceed bounded row budget")
            facts.write_parquet(statements / f"{symbol}.parquet", compression="zstd")
            legacy = normalize_facts(payload, symbol, observed, accepted, bank=bank)
            if "fundamentals" in prior and (prior["fundamentals"] / f"{symbol}.parquet").exists():
                old_legacy = pl.read_parquet(prior["fundamentals"] / f"{symbol}.parquet")
                if bank:
                    old_legacy = old_legacy.filter(
                        (pl.col("metric") != "revenue")
                        | (pl.col("tag") == "RevenuesNetOfInterestExpense")
                    )
                legacy = pl.concat([old_legacy, legacy]).unique(
                    [c for c in legacy.columns if c != "observed_at"],
                    keep="first",
                    maintain_order=True,
                )
            legacy.write_parquet(fundamentals / f"{symbol}.parquet", compression="zstd")
            quarter = reconciled_quarters(facts)
            quarter.write_parquet(quarters / f"{symbol}.parquet", compression="zstd")
            filing_frame = pl.DataFrame(
                [
                    {
                        "symbol": symbol,
                        "company_id": f"cik:{cik:010d}",
                        "cik": cik,
                        "accession": row["accessionNumber"],
                        "form": row.get("form"),
                        "filed": row.get("filingDate"),
                        "report_date": row.get("reportDate"),
                        "accepted_at": row.get("accepted_at"),
                        "primary_document": row.get("primaryDocument"),
                        "items": row.get("items"),
                        "observed_at": observed,
                    }
                    for row in rows
                ],
                infer_schema_length=None,
            ).with_columns(pl.col("accepted_at").cast(pl.Datetime("us", "UTC")))
            filing_frame.write_parquet(filings / f"{symbol}.parquet", compression="zstd")
            metrics = (
                facts.group_by("metric", "period_kind")
                .len()
                .sort("metric", "period_kind")
                .to_dicts()
            )
            report["symbols"][symbol] = {
                "cik": cik,
                "name": submissions.get("name"),
                "sic": submissions.get("sic"),
                "bank_policy": str(submissions.get("sic", "")).startswith(("60", "61", "62", "63")),
                "facts": facts.height,
                "metrics": metrics,
                "financial_first_period": str(facts["period_end"].min()),
                "financial_last_period": str(facts["period_end"].max()),
                "exact_acceptance_rows": facts.filter(~pl.col("availability_proxy")).height,
                "proxy_rows": facts.filter(pl.col("availability_proxy")).height,
                "filing_rows": filing_frame.height,
                "historical_pages": len(links),
                "new_historical_requests": len(
                    [link for link in links if link["name"] not in seen]
                ),
                "forms": filing_frame.group_by("form").len().sort("form").to_dicts(),
                "direct_quarters": quarter.height,
                "forecast_complete_quarters": quarter.drop_nulls(
                    ["revenue_first_reported", "net_income_first_reported", "eps_first_reported"]
                ).height,
            }
            atomic_json(
                Path("var/financial-collection-progress.json"),
                {"completed_symbols": list(report["symbols"]), "current": symbol},
            )
        for name, stage in [
            ("statements", statements),
            ("filings", filings),
            ("fundamentals", fundamentals),
            ("quarters", quarters),
        ]:
            if name in prior:
                for file in prior[name].glob("*.parquet"):
                    if file.stem not in symbols:
                        shutil.copy2(file, stage / file.name)
    report["snapshots"] = {
        name: store.current(name).name
        for name in ("statements", "filings", "fundamentals", "quarters")
    }
    atomic_json(Path("docs/reports/financial-coverage.json"), report)
    return report
