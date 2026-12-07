from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import polars as pl

TAGS = {
    "revenue": [
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
    ],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "operating_income": ["OperatingIncomeLoss"],
    "eps": ["EarningsPerShareDiluted"],
    "assets": ["Assets"],
    "liabilities": ["Liabilities"],
}
FACT_SCHEMA: dict[str, Any] = {
    "symbol": pl.String,
    "metric": pl.String,
    "tag": pl.String,
    "priority": pl.Int32,
    "unit": pl.String,
    "period_start": pl.Date,
    "period_end": pl.Date,
    "value": pl.Float64,
    "accession": pl.String,
    "form": pl.String,
    "available_at": pl.Datetime("us", "UTC"),
    "observed_at": pl.Datetime("us", "UTC"),
    "availability_proxy": pl.Boolean,
}


def acceptance_times(submissions: dict[str, Any]) -> dict[str, datetime]:
    recent = submissions.get("filings", {}).get("recent", {})
    output = {}
    for accession, instant in zip(
        recent.get("accessionNumber", []), recent.get("acceptanceDateTime", []), strict=False
    ):
        parsed = datetime.fromisoformat(instant.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("SEC acceptance timestamp missing timezone")
        output[accession] = parsed.astimezone(UTC)
    return output


def normalize_facts(
    payload: dict[str, Any],
    symbol: str,
    observed_at: datetime,
    accepted: dict[str, datetime] | None = None,
    bank: bool = False,
) -> pl.DataFrame:
    accepted = accepted or {}
    records = []
    for metric, tags in TAGS.items():
        if (
            metric == "revenue"
            and bank
            and "RevenuesNetOfInterestExpense" in payload.get("facts", {}).get("us-gaap", {})
        ):
            tags = ["RevenuesNetOfInterestExpense"]
        unit = "USD/shares" if metric == "eps" else "USD"
        for priority, tag in enumerate(tags):
            units = payload.get("facts", {}).get("us-gaap", {}).get(tag, {}).get("units", {})
            for fact in units.get(unit, []):
                if fact.get("form") not in ("10-Q", "10-K", "10-Q/A", "10-K/A"):
                    continue
                if not fact.get("filed") or not fact.get("end") or "val" not in fact:
                    continue
                end = date.fromisoformat(fact["end"])
                start = date.fromisoformat(fact["start"]) if fact.get("start") else None
                if metric not in ("assets", "liabilities") and (
                    start is None or not 70 <= (end - start).days <= 110
                ):
                    continue
                accession = fact.get("accn", "")
                precise = accepted.get(accession)
                filed = date.fromisoformat(fact["filed"])
                available = precise or datetime.combine(
                    filed + timedelta(days=1), time.min, ZoneInfo("America/New_York")
                ).astimezone(UTC)
                records.append(
                    {
                        "symbol": symbol,
                        "metric": metric,
                        "tag": tag,
                        "priority": priority,
                        "unit": unit,
                        "period_start": start,
                        "period_end": end,
                        "value": float(fact["val"]),
                        "accession": accession,
                        "form": fact["form"],
                        "available_at": available,
                        "observed_at": observed_at,
                        "availability_proxy": precise is None,
                    }
                )
    return pl.DataFrame(records, schema=FACT_SCHEMA).filter(pl.col("value").is_finite())


def known_facts(
    facts: pl.DataFrame, cutoff: datetime, first_reported: bool = False
) -> pl.DataFrame:
    if cutoff.tzinfo is None:
        raise ValueError("Timezone-aware cutoff required")
    # Availability determines the revision; tag priority breaks ties within the same release.
    if first_reported:
        return (
            facts.filter(pl.col("available_at") < cutoff)
            .sort(["symbol", "metric", "period_end", "available_at", "priority", "accession"])
            .unique(["symbol", "metric", "period_end"], keep="first", maintain_order=True)
        )
    return (
        facts.filter(pl.col("available_at") < cutoff)
        .sort(
            ["symbol", "metric", "period_end", "available_at", "priority", "accession"],
            descending=[False, False, False, True, False, False],
        )
        .unique(["symbol", "metric", "period_end"], keep="first", maintain_order=True)
    )


def financial_releases(facts: pl.DataFrame) -> pl.DataFrame:
    """Reconstruct ratios at each release, retaining missing coverage instead of zero filling."""
    records = []
    for symbol in facts["symbol"].unique().to_list():
        issuer = facts.filter(pl.col("symbol") == symbol)
        for available in sorted(issuer["available_at"].unique().to_list()):
            # Include the release itself here; downstream joins strictly exclude equal timestamps.
            known = known_facts(issuer, available + timedelta(microseconds=1))
            latest: dict[str, dict[str, Any]] = {}
            for metric in TAGS:
                group = known.filter(pl.col("metric") == metric).sort("period_end", descending=True)
                if group.height:
                    latest[metric] = group.row(0, named=True)

            def aligned_ratio(a: str, b: str, latest: dict[str, Any] = latest) -> float | None:
                if a not in latest or b not in latest:
                    return None
                x, y = latest[a], latest[b]
                if x["period_end"] != y["period_end"] or y["value"] == 0:
                    return None
                return x["value"] / y["value"]

            def yearly_growth(
                metric: str, latest: dict[str, Any] = latest, known: pl.DataFrame = known
            ) -> float | None:
                if metric not in latest:
                    return None
                current = latest[metric]
                previous = known.filter(
                    (pl.col("metric") == metric)
                    & (
                        (pl.lit(current["period_end"]) - pl.col("period_end"))
                        .dt.total_days()
                        .is_between(350, 380)
                    )
                )
                if previous.height != 1 or previous["value"][0] == 0:
                    return None
                return (current["value"] - previous["value"][0]) / abs(previous["value"][0])

            records.append(
                {
                    "symbol": symbol,
                    "available_at": available,
                    "revenue_yoy": yearly_growth("revenue"),
                    "eps_yoy": yearly_growth("eps"),
                    "profit_margin": aligned_ratio("net_income", "revenue"),
                    "liabilities_assets": aligned_ratio("liabilities", "assets"),
                }
            )
    return pl.DataFrame(
        records,
        schema={
            "symbol": pl.String,
            "available_at": pl.Datetime("us", "UTC"),
            "revenue_yoy": pl.Float64,
            "eps_yoy": pl.Float64,
            "profit_margin": pl.Float64,
            "liabilities_assets": pl.Float64,
        },
    )


def normalize_macro(payload: dict[str, Any], series: str, observed_at: datetime) -> pl.DataFrame:
    records = []
    for obs in payload.get("observations", []):
        if obs.get("value") == ".":
            value = None
        else:
            value = float(obs["value"])
        vintage = date.fromisoformat(obs["realtime_start"])
        # Date-only vintage is conservatively usable on the following UTC day.
        records.append(
            {
                "series": series,
                "period": date.fromisoformat(obs["date"]),
                "vintage": vintage,
                "realtime_end": obs.get("realtime_end"),
                "value": value,
                "available_at": datetime.combine(vintage + timedelta(days=1), time.min, UTC),
                "observed_at": observed_at,
                "availability_proxy": True,
            }
        )
    return pl.DataFrame(
        records,
        schema={
            "series": pl.String,
            "period": pl.Date,
            "vintage": pl.Date,
            "realtime_end": pl.String,
            "value": pl.Float64,
            "available_at": pl.Datetime("us", "UTC"),
            "observed_at": pl.Datetime("us", "UTC"),
            "availability_proxy": pl.Boolean,
        },
    )
