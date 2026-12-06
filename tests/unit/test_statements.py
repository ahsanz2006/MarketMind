"""SYNTHETIC financial observations, not company results."""

from datetime import UTC, datetime

import polars as pl

from equity.data.financials import financial_snapshot, reconcile_cumulative
from equity.data.statements import (
    filing_rows,
    known_statements,
    normalize_statements,
    reconciled_quarters,
)


def fixture():
    base = {
        "start": "2020-01-01",
        "end": "2020-03-31",
        "filed": "2020-05-01",
        "form": "10-Q",
        "accn": "0000000001-20-000001",
        "fy": 2020,
        "fp": "Q1",
        "val": 100,
    }
    facts = {
        "cik": 1,
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            base,
                            {**base, "start": "2019-01-01", "end": "2019-12-31", "val": 400},
                        ]
                    }
                },
                "NetIncomeLoss": {"units": {"USD": [{**base, "val": 10}]}},
                "EarningsPerShareDiluted": {"units": {"USD/shares": [{**base, "val": 1}]}},
            }
        },
    }
    filings = [
        {
            "accessionNumber": base["accn"],
            "accepted_at": datetime(2020, 5, 1, 21, tzinfo=UTC),
            "primaryDocument": "synthetic.htm",
            "reportDate": "2020-03-31",
        }
    ]
    return facts, filings


def test_duration_original_values_and_sec_first_release():
    payload, filings = fixture()
    facts = normalize_statements(payload, "SYN", datetime.now(UTC), filings)
    assert facts.filter(pl.col("period_kind") == "annual").height == 1
    assert facts.filter(pl.col("metric") == "revenue")["original_value"].to_list() == ["100", "400"]
    quarter = reconciled_quarters(facts)
    assert quarter.height == 1 and quarter["revenue_first_reported"][0] == 100
    assert quarter["eps_first_reported"][0] == 1
    assert quarter["first_release_at"][0] == filings[0]["accepted_at"]
    assert quarter["release_basis"][0] == "earliest_available_SEC_filing_not_IR_release"


def test_statement_revisions_never_appear_early():
    payload, filings = fixture()
    first = normalize_statements(payload, "SYN", datetime.now(UTC), filings)
    payload["facts"]["us-gaap"]["Revenues"]["units"]["USD"][0].update(
        val=999, accn="0000000001-20-000002", filed="2020-08-01", form="10-Q/A"
    )
    filings.append(
        {
            "accessionNumber": "0000000001-20-000002",
            "accepted_at": datetime(2020, 8, 1, tzinfo=UTC),
            "primaryDocument": "amend.htm",
            "reportDate": "2020-03-31",
        }
    )
    later = normalize_statements(payload, "SYN", datetime.now(UTC), filings)
    all_facts = pl.concat([first, later])
    assert (
        known_statements(all_facts, datetime(2020, 6, 1, tzinfo=UTC)).filter(
            (pl.col("metric") == "revenue") & (pl.col("period_kind") == "quarter")
        )["value"][0]
        == 100
    )
    assert (
        known_statements(all_facts, datetime(2020, 9, 1, tzinfo=UTC)).filter(
            (pl.col("metric") == "revenue") & (pl.col("period_kind") == "quarter")
        )["value"][0]
        == 999
    )
    assert reconciled_quarters(all_facts)["revenue_first_reported"][0] == 100


def test_comparative_fiscal_labels_are_not_issuer_quarters():
    payload, filings = fixture()
    filings[0]["reportDate"] = "2020-06-30"
    facts = normalize_statements(payload, "SYN", datetime.now(UTC), filings)
    assert reconciled_quarters(facts).is_empty()


def test_historical_acceptance_metadata_is_merged():
    recent = {
        "filings": {
            "recent": {"accessionNumber": ["new"], "acceptanceDateTime": ["2020-05-01T21:00:00Z"]}
        }
    }
    old = {"accessionNumber": ["old"], "acceptanceDateTime": ["2010-05-01T21:00:00Z"]}
    rows = filing_rows(recent, [old])
    assert len(rows) == 2 and rows[1]["accepted_at"].year == 2010


def test_ytd_difference_requires_one_filing_vintage_and_never_eps():
    payload, filings = fixture()
    first = payload["facts"]["us-gaap"]["Revenues"]["units"]["USD"][0]
    payload["facts"]["us-gaap"]["Revenues"]["units"]["USD"] = [
        first,
        {**first, "end": "2020-06-30", "val": 250},
    ]
    eps = payload["facts"]["us-gaap"]["EarningsPerShareDiluted"]["units"]["USD/shares"][0]
    payload["facts"]["us-gaap"]["EarningsPerShareDiluted"]["units"]["USD/shares"].append(
        {**eps, "end": "2020-06-30", "val": 3}
    )
    facts = normalize_statements(payload, "SYN", datetime.now(UTC), filings)
    derived = reconcile_cumulative(facts)
    assert derived.height == 1 and derived["metric"][0] == "revenue" and derived["value"][0] == 150
    assert derived["original_value"][0] is None and derived["calculated_value"][0] == "150"
    changed = facts.with_columns(
        pl.when(pl.col("period_kind") == "ytd_6m")
        .then(pl.lit("another-filing"))
        .otherwise(pl.col("accession"))
        .alias("accession")
    )
    assert reconcile_cumulative(changed).is_empty()


def test_zero_is_preserved_and_bank_ratios_abstain():
    payload, filings = fixture()
    payload["facts"]["us-gaap"]["NetIncomeLoss"]["units"]["USD"][0]["val"] = 0
    facts = normalize_statements(payload, "SYN", datetime.now(UTC), filings)
    result = financial_snapshot(facts, datetime(2020, 6, 1, tzinfo=UTC), bank=True)
    assert result["profit_margin"] == 0
    assert result["interest_coverage"] is None and result["debt_equity"] is None
    assert result["current_ratio"] is None and result["pe_ratio"] is None
