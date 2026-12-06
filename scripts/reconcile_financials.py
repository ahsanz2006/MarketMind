"""Build ratio timelines and explicit same-filing cumulative derivations from accepted SEC facts."""

import json
from datetime import UTC, datetime
from pathlib import Path

import polars as pl

from equity.core.config import Settings
from equity.core.resources import heavy_work
from equity.data.financials import FINANCIAL_INDICATORS, financial_timeline, reconcile_cumulative
from equity.data.storage import SnapshotStore, atomic_json


@heavy_work
def main() -> None:
    settings = Settings()
    store = SnapshotStore(settings.data_dir / "curated")
    source = store.current("statements", verify=True)
    quarters = store.current("quarters", verify=True)
    coverage = json.loads(Path("docs/reports/financial-coverage.json").read_text())
    report = {
        "checked_at": datetime.now(UTC),
        "statements_snapshot": source.name,
        "quarters_snapshot": quarters.name,
        "companies": {},
    }
    metadata = {
        "statements_snapshot": source.name,
        "definition_version": "financial-v2",
        "availability": "SEC acceptance or next-day filing-date proxy",
        "sector_policy": "Current SEC SIC used to suppress inappropriate bank ratios, not a historical sector predictive feature",
    }
    with (
        store.writer("financial_indicators", metadata) as stage,
        store.writer("derived_statements", metadata) as derived_stage,
    ):
        for file in sorted(source.glob("*.parquet")):
            symbol = file.stem
            facts = pl.read_parquet(file)
            derived = reconcile_cumulative(facts)
            if not derived.is_empty():
                derived.write_parquet(derived_stage / file.name)
            else:
                pl.DataFrame(
                    schema={**facts.schema, "calculated_value": pl.String, "derivation": pl.String}
                ).write_parquet(derived_stage / file.name)
            ratios = financial_timeline(facts, coverage["symbols"][symbol]["bank_policy"])
            ratios.write_parquet(stage / file.name, compression="zstd")
            q = pl.read_parquet(quarters / file.name)
            assert q.unique(["symbol", "fiscal_index"]).height == q.height
            inversions = (
                q.sort("fiscal_index")
                .filter(pl.col("first_release_at") <= pl.col("first_release_at").shift(1))
                .height
            )
            report["companies"][symbol] = {
                "facts": facts.height,
                "quarters": q.height,
                "ambiguous_release_order_rows": inversions,
                "same_filing_derived_quarters": derived.height,
                "ratio_snapshots": ratios.height,
                "first_period": str(facts["period_end"].min()),
                "last_period": str(facts["period_end"].max()),
                "indicator_nonmissing": {
                    name: ratios.height - ratios[name].null_count() for name in FINANCIAL_INDICATORS
                },
                "bank_policy": coverage["symbols"][symbol]["bank_policy"],
            }
    report["limitations"] = [
        "First SEC filing values are not independently verified issuer IR first releases",
        "Visa company-wide EPS absent from Company Facts",
        "XOM current holding-company CIK has short history; no unverified predecessor merge",
        "EPS is never differenced; derived fiscal values retain same-filing lineage",
        "Valuation multiples and EBITDA remain unavailable without consistent reliable inputs",
    ]
    atomic_json(Path("docs/reports/financial-reconciliation.json"), report)
    print(
        json.dumps(
            {
                "companies": len(report["companies"]),
                "source": source.name,
                "derived": sum(
                    x["same_filing_derived_quarters"] for x in report["companies"].values()
                ),
                "release_order_inversions": sum(
                    x["ambiguous_release_order_rows"] for x in report["companies"].values()
                ),
            }
        )
    )


if __name__ == "__main__":
    main()
