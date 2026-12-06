from datetime import UTC, datetime
from decimal import Decimal

import polars as pl
import pytest

from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.data.storage import SnapshotStore
from equity.domain.ledger import Transaction, replay
from equity.services.holding_intelligence import ScenarioRequest, scenario
from equity.services.intelligence import snapshot_page


def test_scenario_decimal_cash_is_not_shocked():
    at = datetime(2020, 1, 1, tzinfo=UTC)
    value = replay(
        [
            Transaction(kind="DEPOSIT", amount="1000", occurred_at=at),
            Transaction(kind="BUY", symbol="SYN", quantity="2.5", price="100", occurred_at=at),
        ],
        {"SYN": Decimal("120")},
    )
    result = scenario(value, ScenarioRequest(shocks={"SYN": Decimal("-.25")}))
    assert Decimal(result["current_nav"]) == 1050
    assert Decimal(result["hypothetical_change"]) == -75
    assert Decimal(result["hypothetical_nav"]) == 975
    with pytest.raises(EquityError):
        scenario(value, ScenarioRequest(shocks={"FOREIGN": Decimal("-.1")}))


def test_snapshot_pagination_is_pinned_and_future_records_excluded(tmp_path):
    settings = Settings(_env_file=None, data_dir=tmp_path)
    store = SnapshotStore(tmp_path / "curated")
    rows = pl.DataFrame(
        {
            "symbol": ["SYN"] * 3,
            "available_at": [datetime(2020, y, 1, tzinfo=UTC) for y in (1, 2, 3)],
            "financial_period_end": [datetime(2019, 1, 1).date()] * 3,
            "free_cash_flow": [100.0, None, 300.0],
        }
    )
    with store.writer("financial_indicators", {"synthetic": True}) as stage:
        rows.write_parquet(stage / "test.parquet")
    page = snapshot_page(
        settings, "financial_indicators", "SYN", datetime(2020, 2, 15, tzinfo=UTC), limit=1
    )
    assert page["data"][0]["free_cash_flow"] is None
    assert page["next_offset"] == 1
    with store.writer("financial_indicators", {"synthetic": True}) as stage:
        rows.head(1).write_parquet(stage / "test.parquet")
    following = snapshot_page(
        settings,
        "financial_indicators",
        "SYN",
        datetime(2020, 2, 15, tzinfo=UTC),
        offset=1,
        limit=1,
        snapshot_id=page["snapshot_id"],
    )
    assert following["data"][0]["free_cash_flow"] == "100.0"
    assert following["next_offset"] is None
