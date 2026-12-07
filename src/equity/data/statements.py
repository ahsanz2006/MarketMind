"""SEC facts with original units, fiscal labels, filing lineage and explicit duration semantics."""

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

import polars as pl

# Ordered alternatives are concept preferences, not permission to combine incompatible definitions.
CONCEPTS: dict[str, tuple[str, list[str]]] = {
    "revenue": (
        "duration",
        [
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "Revenues",
            "SalesRevenueNet",
            "RevenueFromContractWithCustomerIncludingAssessedTax",
        ],
    ),
    "cost_of_revenue": (
        "duration",
        ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"],
    ),
    "gross_profit": ("duration", ["GrossProfit"]),
    "operating_expenses": ("duration", ["OperatingExpenses"]),
    "operating_income": ("duration", ["OperatingIncomeLoss"]),
    "pretax_income": (
        "duration",
        [
            "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
            "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
        ],
    ),
    "net_income": ("duration", ["NetIncomeLoss", "ProfitLoss"]),
    "basic_eps": ("eps", ["EarningsPerShareBasic"]),
    "eps": ("eps", ["EarningsPerShareDiluted"]),
    "assets": ("instant", ["Assets"]),
    "current_assets": ("instant", ["AssetsCurrent"]),
    "liabilities": ("instant", ["Liabilities"]),
    "current_liabilities": ("instant", ["LiabilitiesCurrent"]),
    "equity": (
        "instant",
        [
            "StockholdersEquity",
            "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        ],
    ),
    "cash": ("instant", ["CashAndCashEquivalentsAtCarryingValue"]),
    "short_term_debt": ("instant", ["ShortTermBorrowings", "ShortTermDebtCurrent"]),
    "long_term_debt": ("instant", ["LongTermDebtNoncurrent", "LongTermDebt"]),
    "retained_earnings": ("instant", ["RetainedEarningsAccumulatedDeficit"]),
    "operating_cash_flow": ("duration", ["NetCashProvidedByUsedInOperatingActivities"]),
    "investing_cash_flow": ("duration", ["NetCashProvidedByUsedInInvestingActivities"]),
    "financing_cash_flow": ("duration", ["NetCashProvidedByUsedInFinancingActivities"]),
    "capex": ("duration", ["PaymentsToAcquirePropertyPlantAndEquipment"]),
    "dividends_paid": ("duration", ["PaymentsOfDividends", "PaymentsOfDividendsCommonStock"]),
    "repurchases": ("duration", ["PaymentsForRepurchaseOfCommonStock"]),
    "interest_expense": (
        "duration",
        ["InterestExpenseNonOperating", "InterestAndDebtExpense", "InterestExpense"],
    ),
    "depreciation_amortization": (
        "duration",
        [
            "DepreciationDepletionAndAmortization",
            "DepreciationDepletionAndAmortizationPropertyPlantAndEquipment",
        ],
    ),
    "shares_outstanding": ("shares", ["CommonStockSharesOutstanding"]),
}

SCHEMA: dict[str, Any] = {
    "symbol": pl.String,
    "company_id": pl.String,
    "cik": pl.Int64,
    "metric": pl.String,
    "taxonomy": pl.String,
    "concept": pl.String,
    "priority": pl.Int32,
    "unit": pl.String,
    "currency": pl.String,
    "original_value": pl.String,
    "value": pl.Float64,
    "period_start": pl.Date,
    "period_end": pl.Date,
    "period_kind": pl.String,
    "fiscal_year_reported": pl.Int32,
    "fiscal_period_reported": pl.String,
    "filed": pl.Date,
    "accepted_at": pl.Datetime("us", "UTC"),
    "filing_report_date": pl.Date,
    "available_at": pl.Datetime("us", "UTC"),
    "first_known_at": pl.Datetime("us", "UTC"),
    "observed_at": pl.Datetime("us", "UTC"),
    "availability_proxy": pl.Boolean,
    "accession": pl.String,
    "form": pl.String,
    "source_url": pl.String,
    "frame": pl.String,
    "revision_status": pl.String,
}


def filing_rows(
    submissions: dict[str, Any], history: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    output = []
    for arrays in [submissions.get("filings", {}).get("recent", {}), *(history or [])]:
        count = len(arrays.get("accessionNumber", []))
        for index in range(count):
            row = {
                key: values[index]
                for key, values in arrays.items()
                if isinstance(values, list) and len(values) == count
            }
            accepted = row.get("acceptanceDateTime")
            if accepted:
                instant = datetime.fromisoformat(accepted.replace("Z", "+00:00"))
                if instant.tzinfo is None:
                    raise ValueError("SEC acceptance timestamps must carry a timezone")
                row["accepted_at"] = instant.astimezone(UTC)
            else:
                row["accepted_at"] = None
            output.append(row)
    return output


def duration_kind(start: date | None, end: date, metric_kind: str) -> str:
    if metric_kind in ("instant", "shares"):
        return "instant" if start is None else "other"
    if start is None:
        return "unknown"
    days = (end - start).days + 1
    if 70 <= days <= 110:
        return "quarter"
    if 140 <= days <= 200:
        return "ytd_6m"
    if 210 <= days <= 300:
        return "ytd_9m"
    if 330 <= days <= 385:
        return "annual"
    return "other"


def normalize_statements(
    payload: dict[str, Any],
    symbol: str,
    observed_at: datetime,
    filings: list[dict[str, Any]],
    bank: bool = False,
) -> pl.DataFrame:
    cik = int(payload["cik"])
    by_accession = {row["accessionNumber"]: row for row in filings}
    records = []
    for metric, (kind, concepts) in CONCEPTS.items():
        if (
            metric == "revenue"
            and bank
            and "RevenuesNetOfInterestExpense" in payload.get("facts", {}).get("us-gaap", {})
        ):
            concepts = ["RevenuesNetOfInterestExpense"]
        required_unit = "USD/shares" if kind == "eps" else "shares" if kind == "shares" else "USD"
        for priority, concept in enumerate(concepts):
            units = payload.get("facts", {}).get("us-gaap", {}).get(concept, {}).get("units", {})
            for unit, observations in units.items():
                if unit != required_unit:
                    continue
                for fact in observations:
                    if fact.get("form") not in (
                        "10-Q",
                        "10-K",
                        "10-Q/A",
                        "10-K/A",
                        "8-K",
                        "8-K/A",
                    ) or not all(k in fact for k in ("end", "filed", "val", "accn")):
                        continue
                    try:
                        original = Decimal(str(fact["val"]))
                    except InvalidOperation:
                        continue
                    if not original.is_finite():
                        continue
                    end = date.fromisoformat(fact["end"])
                    start = date.fromisoformat(fact["start"]) if fact.get("start") else None
                    filed = date.fromisoformat(fact["filed"])
                    filing = by_accession.get(fact["accn"], {})
                    accepted = filing.get("accepted_at")
                    available = accepted or datetime.combine(
                        filed + timedelta(days=1), time.min, ZoneInfo("America/New_York")
                    ).astimezone(UTC)
                    accession = fact["accn"]
                    document = filing.get("primaryDocument", "")
                    # Source URLs are constructed from SEC identifiers, never fetched arbitrary URLs.
                    if "/" in document or ".." in document:
                        document = ""
                    source = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{document}"
                    records.append(
                        {
                            "symbol": symbol,
                            "company_id": f"cik:{cik:010d}",
                            "cik": cik,
                            "metric": metric,
                            "taxonomy": "us-gaap",
                            "concept": concept,
                            "priority": priority,
                            "unit": unit,
                            "currency": "USD" if kind != "shares" else None,
                            "original_value": str(original),
                            "value": float(original),
                            "period_start": start,
                            "period_end": end,
                            "period_kind": duration_kind(start, end, kind),
                            "fiscal_year_reported": fact.get("fy"),
                            "fiscal_period_reported": fact.get("fp"),
                            "filed": filed,
                            "accepted_at": accepted,
                            "available_at": available,
                            "filing_report_date": date.fromisoformat(filing["reportDate"])
                            if filing.get("reportDate")
                            else None,
                            "first_known_at": available,
                            "observed_at": observed_at,
                            "availability_proxy": accepted is None,
                            "accession": accession,
                            "form": fact["form"],
                            "source_url": source,
                            "frame": fact.get("frame"),
                            "revision_status": "amendment"
                            if fact["form"].endswith("/A")
                            else "reported_vintage",
                        }
                    )
    return pl.DataFrame(records, schema=SCHEMA).unique(
        [c for c in SCHEMA if c != "observed_at"], maintain_order=True
    )


def known_statements(facts: pl.DataFrame, cutoff: datetime) -> pl.DataFrame:
    if cutoff.tzinfo is None:
        raise ValueError("Timezone-aware cutoff required")
    return (
        facts.filter(pl.col("available_at") < cutoff)
        .sort(["available_at", "priority", "accession"], descending=[True, False, False])
        .unique(
            ["symbol", "metric", "period_start", "period_end", "unit"],
            keep="first",
            maintain_order=True,
        )
    )


def reconciled_quarters(facts: pl.DataFrame) -> pl.DataFrame:
    """Direct standalone quarter values only. First SEC report is not an issuer IR first release.

    Fiscal labels are accepted only from prompt original 10-Q/10-K filings, never later comparative
    years. Q4 must be a directly reported standalone duration; EPS is never differenced or summed.
    """
    direct = facts.filter(
        (pl.col("period_kind") == "quarter")
        & pl.col("form").is_in(["10-Q", "10-K"])
        & (pl.col("period_end") == pl.col("filing_report_date"))
        & ((pl.col("filed") - pl.col("period_end")).dt.total_days().is_between(0, 150))
    )
    direct = direct.sort(["available_at", "priority"]).unique(
        ["symbol", "metric", "period_end"], keep="first", maintain_order=True
    )
    rows = []
    for symbol, group in direct.group_by("symbol", maintain_order=True):
        for end, quarter in group.group_by("period_end", maintain_order=True):
            base = quarter.sort(["available_at", "priority"]).row(0, named=True)
            period = base["fiscal_period_reported"]
            number = {"Q1": 1, "Q2": 2, "Q3": 3, "FY": 4}.get(period)
            fy = base["fiscal_year_reported"]
            if number is None or fy is None:
                continue
            record: dict[str, Any] = {
                "symbol": symbol[0],
                "period_end": end[0],
                "fiscal_index": fy * 4 + number - 1,
                "fiscal_year": fy,
                "fiscal_quarter": number,
                "first_release_at": base["available_at"],
                "release_basis": "earliest_available_SEC_filing_not_IR_release",
                "accession": base["accession"],
                "source_url": base["source_url"],
            }
            for metric in ("revenue", "net_income", "eps", "operating_income"):
                values = quarter.filter(
                    (pl.col("metric") == metric) & (pl.col("accession") == base["accession"])
                )
                record[f"{metric}_first_reported"] = (
                    values["value"][0] if values.height == 1 else None
                )
            rows.append(record)
    if not rows:
        return pl.DataFrame(
            schema={
                "symbol": pl.String,
                "fiscal_index": pl.Int64,
                "period_end": pl.Date,
                "first_release_at": pl.Datetime("us", "UTC"),
                **{
                    f"{m}_first_reported": pl.Float64
                    for m in ("revenue", "net_income", "eps", "operating_income")
                },
            }
        )
    output = pl.DataFrame(rows).with_columns(
        pl.col("first_release_at").cast(pl.Datetime("us", "UTC")),
        pl.col(
            "revenue_first_reported",
            "net_income_first_reported",
            "eps_first_reported",
            "operating_income_first_reported",
        ).cast(pl.Float64),
    )
    # Ambiguous fiscal labels cannot silently produce several rows for the same forecasting quarter.
    return output.join(
        output.group_by("symbol", "fiscal_index")
        .len()
        .filter(pl.col("len") == 1)
        .select("symbol", "fiscal_index"),
        on=["symbol", "fiscal_index"],
        how="semi",
    ).sort("symbol", "fiscal_index")
