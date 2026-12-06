from datetime import date
from decimal import Decimal as D

import pytest

from equity.domain.ledger import Holding, Valuation
from equity.domain.performance import modified_dietz, xirr
from equity.domain.risk import RiskLimits, portfolio_risk


def test_flows_not_misclassified_as_gains():
    assert modified_dietz(100, 210, [(100, 0.5)]) == pytest.approx(10 / 150)
    assert modified_dietz(0, 10, [(10, 0)]) is None
    rate = xirr([(date(2020, 1, 1), -100), (date(2021, 1, 1), 110)])
    assert rate == pytest.approx(0.1, abs=0.001)
    with pytest.raises(ValueError):
        xirr([(date(2020, 1, 1), -100), (date(2021, 1, 1), 300), (date(2022, 1, 1), -200)])


def test_owner_risk_thresholds():
    value = Valuation(
        cash=D(50),
        net_contributions=D(100),
        realized_pnl=D(0),
        dividend_income=D(0),
        expenses=D(0),
        securities_value=D(50),
        nav=D(100),
        unrealized_pnl=D(0),
        total_pnl=D(0),
        missing_marks=[],
        holdings=[
            Holding(
                symbol="SYN",
                quantity=D(1),
                cost_basis=D(50),
                mark=D(50),
                market_value=D(50),
                unrealized_pnl=D(0),
            )
        ],
    )
    assert portfolio_risk(value)["alerts"]
    assert not portfolio_risk(value, limits=RiskLimits(max_position_weight=0.75))["alerts"]
