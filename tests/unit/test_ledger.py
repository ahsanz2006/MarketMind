from datetime import UTC, datetime
from decimal import Decimal as D

import pytest
from pydantic import ValidationError

from equity.domain.ledger import Transaction, replay


def tx(kind: str, **kwargs) -> Transaction:
    return Transaction(kind=kind, occurred_at=datetime(2020, 1, 1, tzinfo=UTC), **kwargs)


def test_worked_accounting_and_missing_marks():
    ledger = [
        tx("DEPOSIT", amount="500"),
        tx("BUY", symbol="SYN", quantity="2", price="100", fee="1"),
        tx("SELL", symbol="SYN", quantity="1", price="130", fee="1"),
    ]
    value = replay(ledger, {"SYN": D(120)})
    assert value.cash == D(428)
    assert value.realized_pnl == D("28.5")
    assert value.unrealized_pnl == D("19.5")
    assert value.nav == D(548)
    assert value.total_pnl == D(48)
    missing = replay(ledger, {})
    assert missing.nav is None and missing.total_pnl is None
    assert missing.holdings[0].quantity == 1 and missing.missing_marks == ["SYN"]
    assert isinstance(value.model_dump(mode="json")["cash"], str)


def test_splits_dividends_and_full_liquidation():
    ledger = [
        tx("DEPOSIT", amount="1000"),
        tx("BUY", symbol="SYN", quantity="3", price="100", fee="1"),
        tx("SPLIT", symbol="SYN", quantity="2"),
        tx("DIVIDEND", symbol="SYN", amount="20", fee="1"),
        tx("SELL", symbol="SYN", quantity="6", price="60", fee="1"),
        tx("FEE", amount="3"),
        tx("WITHDRAW", amount="100"),
    ]
    result = replay(ledger, {})
    assert result.holdings == [] and result.nav == D(974)
    assert result.realized_pnl == D(58) and result.dividend_income == D(19)
    assert result.total_pnl == D(74)


@pytest.mark.parametrize(
    "events",
    [
        [tx("SELL", symbol="SYN", quantity="1", price="10")],
        [tx("BUY", symbol="SYN", quantity="1", price="10")],
        [tx("WITHDRAW", amount="1")],
        [tx("SPLIT", symbol="SYN", quantity="2")],
    ],
)
def test_invalid_domain_events(events):
    with pytest.raises(ValueError):
        replay(events, {})


@pytest.mark.parametrize(
    "payload",
    [
        {"kind": "BUY", "symbol": "SYN", "quantity": "1"},
        {"kind": "DEPOSIT", "amount": "10", "fee": "1"},
        {"kind": "FEE", "amount": "10", "quantity": "1"},
        {"kind": "SPLIT", "symbol": "SYN", "quantity": "2", "fee": "1"},
        {"kind": "DEPOSIT", "amount": "NaN"},
        {"kind": "DEPOSIT", "amount": "Infinity"},
        {"kind": "DEPOSIT", "amount": "1.000000001"},
        {"kind": "DEPOSIT", "amount": "-1"},
        {"kind": "DIVIDEND", "amount": "1", "fee": "2"},
    ],
)
def test_request_shapes(payload):
    with pytest.raises(ValidationError):
        tx(**payload)


def test_naive_or_future_times_rejected():
    for instant in (datetime(2020, 1, 1), datetime(2099, 1, 1, tzinfo=UTC)):
        with pytest.raises(ValidationError):
            Transaction(kind="DEPOSIT", amount="1", occurred_at=instant)


def test_repeating_average_cost_identity():
    events = [
        tx("DEPOSIT", amount="100"),
        tx("BUY", symbol="SYN", quantity="3", price="10", fee="0.01"),
    ]
    for _ in range(3):
        events.append(tx("SELL", symbol="SYN", quantity="1", price="11", fee="0.01"))
    result = replay(events, {})
    assert result.total_pnl == D("2.96")
    assert result.holdings == []


@pytest.mark.parametrize("mark", [D("0"), D("-1"), D("NaN"), D("Infinity")])
def test_invalid_marks(mark):
    with pytest.raises(ValueError):
        replay(
            [tx("DEPOSIT", amount="100"), tx("BUY", symbol="SYN", quantity="1", price="10")],
            {"SYN": mark},
        )
