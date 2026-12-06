"""Availability-ordered financial ratios and conservative cumulative-duration reconciliation."""

import json
from datetime import datetime
from decimal import Decimal
from typing import Any

import polars as pl

from equity.data.statements import known_statements

FINANCIAL_INDICATORS = [
    "revenue_yoy",
    "net_income_yoy",
    "eps_yoy",
    "gross_margin",
    "operating_margin",
    "profit_margin",
    "quarter_roa",
    "quarter_roe",
    "liabilities_assets",
    "debt_equity",
    "current_ratio",
    "interest_coverage",
    "free_cash_flow",
]


def reconcile_cumulative(facts: pl.DataFrame) -> pl.DataFrame:
    """Difference only same-accession, same-concept/unit cumulative values. Never difference EPS.

    A cross-filing subtraction can mix restatement vintages, so it remains unavailable here. Direct
    standalone quarters are preferred. Calculated amounts remain explicitly distinct from originals.
    """
    derived = []
    for row in facts.filter(pl.col("period_kind").is_in(["ytd_6m", "ytd_9m", "annual"])).iter_rows(
        named=True
    ):
        if row["metric"] in ("eps", "basic_eps"):
            continue
        candidates = facts.filter(
            (pl.col("symbol") == row["symbol"])
            & (pl.col("metric") == row["metric"])
            & (pl.col("concept") == row["concept"])
            & (pl.col("unit") == row["unit"])
            & (pl.col("accession") == row["accession"])
            & (pl.col("period_start") == row["period_start"])
            & (pl.col("period_end") < row["period_end"])
            & (
                (pl.lit(row["period_end"]) - pl.col("period_end"))
                .dt.total_days()
                .is_between(70, 110)
            )
        )
        if candidates.height != 1:
            continue
        previous = candidates.row(0, named=True)
        direct = facts.filter(
            (pl.col("symbol") == row["symbol"])
            & (pl.col("metric") == row["metric"])
            & (pl.col("accession") == row["accession"])
            & (pl.col("period_end") == row["period_end"])
            & (pl.col("period_kind") == "quarter")
        )
        if direct.height:
            continue
        from datetime import timedelta

        value = Decimal(row["original_value"]) - Decimal(previous["original_value"])
        derived.append(
            {
                **row,
                "original_value": None,
                "value": float(value),
                "calculated_value": str(value),
                "period_start": previous["period_end"] + timedelta(days=1),
                "period_kind": "quarter",
                "revision_status": "derived_same_filing_vintage",
                "derivation": json.dumps(
                    {
                        "method": "cumulative_difference",
                        "accession": row["accession"],
                        "inputs": [row["original_value"], previous["original_value"]],
                        "unit": row["unit"],
                    }
                ),
            }
        )
    return (
        pl.DataFrame(derived, schema_overrides={"value": pl.Float64, "original_value": pl.String})
        if derived
        else pl.DataFrame()
    )


def financial_snapshot(facts: pl.DataFrame, cutoff: datetime, bank: bool = False) -> dict[str, Any]:
    known = known_statements(facts, cutoff)
    quarter = known.filter(pl.col("period_kind") == "quarter")
    end = quarter["period_end"].max() if not quarter.is_empty() else None
    values = {}
    evidence = set()
    for row in known.sort(
        ["period_end", "available_at", "priority"], descending=[True, True, False]
    ).iter_rows(named=True):
        if (
            row["period_end"] == end
            and row["period_kind"] in ("quarter", "instant")
            and row["metric"] not in values
        ):
            values[row["metric"]] = row

    def amount(metric: str) -> float | None:
        row = values.get(metric)
        if row is None:
            return None
        evidence.add(row["accession"])
        return row["value"]

    def ratio(a: str, b: str, positive: bool = True) -> float | None:
        x, y = amount(a), amount(b)
        if x is None or y is None or (y <= 0 if positive else y == 0):
            return None
        if (
            values[a]["period_kind"] == "quarter"
            and values[b]["period_kind"] == "quarter"
            and values[a]["period_start"] != values[b]["period_start"]
        ):
            return None
        return x / y

    def growth(metric: str) -> float | None:
        current = values.get(metric)
        if current is None:
            return None
        previous = quarter.filter(
            (pl.col("metric") == metric)
            & ((pl.lit(end) - pl.col("period_end")).dt.total_days().is_between(350, 380))
        )
        if previous.height != 1 or previous["value"][0] == 0:
            return None
        evidence.add(previous["accession"][0])
        return (current["value"] - previous["value"][0]) / abs(previous["value"][0])

    def return_on(metric: str) -> float | None:
        income = amount("net_income")
        latest = amount(metric)
        prior = (
            known.filter(
                (pl.col("metric") == metric)
                & (pl.col("period_kind") == "instant")
                & ((pl.lit(end) - pl.col("period_end")).dt.total_days().is_between(70, 110))
            )
            if end
            else pl.DataFrame()
        )
        if income is None or latest is None or prior.height != 1:
            return None
        denominator = (latest + prior["value"][0]) / 2
        return income / denominator if denominator > 0 else None

    ocf, capex = amount("operating_cash_flow"), amount("capex")
    fcf = (
        ocf - capex
        if ocf is not None
        and capex is not None
        and values["operating_cash_flow"]["period_start"] == values["capex"]["period_start"]
        else None
    )
    short, long, equity = amount("short_term_debt"), amount("long_term_debt"), amount("equity")
    output = {
        "symbol": facts["symbol"][0] if facts.height else None,
        "available_at": known["available_at"].max() if known.height else None,
        "period_end": end,
        "revenue_yoy": growth("revenue"),
        "net_income_yoy": growth("net_income"),
        "eps_yoy": growth("eps"),
        "gross_margin": ratio("gross_profit", "revenue"),
        "operating_margin": ratio("operating_income", "revenue"),
        "profit_margin": ratio("net_income", "revenue"),
        "quarter_roa": return_on("assets"),
        "quarter_roe": return_on("equity"),
        "liabilities_assets": ratio("liabilities", "assets"),
        "debt_equity": (short + long) / equity
        if not bank and short is not None and long is not None and equity is not None and equity > 0
        else None,
        "current_ratio": ratio("current_assets", "current_liabilities") if not bank else None,
        "interest_coverage": ratio("operating_income", "interest_expense") if not bank else None,
        "free_cash_flow": fcf if not bank else None,
        "pe_ratio": None,
        "price_sales": None,
        "price_book": None,
        "free_cash_flow_yield": None,
        "ev_ebitda": None,
        "ebitda": None,
        "bank_policy": bank,
        "evidence_accessions": sorted(evidence),
        "limitations": [
            "Ratios use aligned known standalone quarters and balance dates",
            "Valuation needs verified share/price/action basis; EBITDA definition unverified",
            "Bank debt/liquidity/interest/FCF ratios suppressed",
            "Return on assets/equity is unannualized quarter income over average available balances",
        ],
    }
    return output


def financial_timeline(facts: pl.DataFrame, bank: bool = False) -> pl.DataFrame:
    from datetime import timedelta

    records = []
    for instant in sorted(facts["available_at"].unique().to_list()):
        record = financial_snapshot(facts, instant + timedelta(microseconds=1), bank)
        records.append(
            {
                "symbol": record["symbol"],
                "available_at": instant,
                "financial_period_end": record["period_end"],
                **{key: record[key] for key in FINANCIAL_INDICATORS},
            }
        )
    return pl.DataFrame(
        records,
        schema_overrides={
            **{key: pl.Float64 for key in FINANCIAL_INDICATORS},
            "available_at": pl.Datetime("us", "UTC"),
            "financial_period_end": pl.Date,
        },
    )
