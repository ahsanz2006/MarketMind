from datetime import UTC, date, datetime

import polars as pl
import pytest

from equity.core.config import Settings
from equity.data.storage import SnapshotStore
from equity.jobs import pipelines
from equity.ml.registry import Registry
from equity.ml.training import fit_market
from equity.providers.adapters import Adapters
from equity.providers.http import Budget, ProviderClient


def test_snapshot_refresh_feature_inference_and_stale_gates(tmp_path, synthetic_bars, monkeypatch):
    settings = Settings(data_dir=tmp_path / "Data", state_dir=tmp_path / "state")

    class SyntheticAdapter:
        def __init__(self, _):
            pass

        def prices(self, symbol, start, end):
            return synthetic_bars.filter(pl.col("symbol") == symbol).with_columns(
                pl.lit(0.0).alias("dividend"),
                pl.lit(0.0).alias("split"),
                pl.lit("USD").alias("currency"),
            )

    monkeypatch.setattr(pipelines, "Adapters", SyntheticAdapter)
    monkeypatch.setattr(pipelines, "completed_session", lambda: date(2023, 12, 29))
    result = pipelines.refresh_prices(settings, ["SYN", "TST", "SPY"], date(2015, 1, 1))
    assert result["symbols"] == 3
    store = SnapshotStore(settings.data_dir / "curated")
    first = store.current("bars", verify=True)
    pipelines.build_features(settings, ["SYN", "TST", "SPY"], date(2015, 1, 1))
    panel = pl.read_parquet(store.current("features") / "panel.parquet")
    model_id, _, _ = fit_market(
        panel, date(2019, 1, 1), date(2021, 1, 1), Registry(settings.data_dir / "models")
    )
    assert pipelines.predict(settings, model_id)["action"] == "WAIT"
    assert store.current("signals", verify=True).exists()
    from equity.api.schemas import SignalsOut
    from equity.services.research import ResearchService

    monkeypatch.setattr("equity.services.research.completed_session", lambda: date(2023, 12, 29))
    public = SignalsOut.model_validate(ResearchService(settings).signals())
    assert public.horizon_sessions == 21 and len(public.data) == 2
    assert all(
        row.action == "WAIT" and 0 <= row.probability_positive_absolute <= 1 for row in public.data
    )
    # A new accepted price snapshot invalidates a panel built from the previous one.
    pipelines.refresh_prices(settings, ["SYN", "TST", "SPY"], date(2015, 1, 1))
    assert store.current("bars") != first
    from equity.core.errors import EquityError

    with pytest.raises(EquityError, match="superseded"):
        ResearchService(settings).signals()
    with pytest.raises(ValueError, match="superseded"):
        pipelines.predict(settings, model_id)
    # A partial/failing refresh never replaces the accepted snapshot.
    accepted = store.current("bars")
    monkeypatch.setattr(pipelines, "completed_session", lambda: date(2024, 1, 2))
    with pytest.raises(ValueError, match="missing"):
        pipelines.refresh_prices(settings, ["SYN", "TST", "SPY"], date(2015, 1, 1))
    assert store.current("bars") == accepted


def test_successful_json_provider_contracts(tmp_path):
    import httpx

    def response(request):
        if "companyfacts" in request.url.path:
            return httpx.Response(200, json={"facts": {}})
        if "submissions" in request.url.path:
            return httpx.Response(200, json={"filings": {"recent": {}}})
        if "company_tickers" in request.url.path:
            return httpx.Response(200, json={"0": {"ticker": "SYN", "cik_str": 42}})
        if "company-news" in request.url.path:
            return httpx.Response(
                200,
                json=[
                    {
                        "headline": "Synthetic fixture",
                        "url": "https://example.com/fixture",
                        "datetime": int(datetime(2020, 1, 1, tzinfo=UTC).timestamp()),
                    }
                ],
            )
        return httpx.Response(
            200,
            json={
                "count": 1,
                "observations": [
                    {
                        "date": "2020-01-01",
                        "value": "1",
                        "realtime_start": "2020-02-01",
                        "realtime_end": "2020-02-01",
                    }
                ],
            },
        )

    settings = Settings(
        state_dir=tmp_path,
        sec_user_agent="Synthetic fixture test@example.invalid",
        finnhub_api_key="synthetic-test-key",
        fred_api_key="synthetic-test-key",
    )
    adapter = Adapters(
        settings, ProviderClient(Budget(tmp_path / "quota"), httpx.MockTransport(response))
    )
    assert adapter.sec(42) == {"facts": {}}
    assert adapter.sec(42, submissions=True) == {"filings": {"recent": {}}}
    assert adapter.ticker_map() == {"SYN": 42}
    news = adapter.news("SYN", date(2020, 1, 1), date(2020, 1, 2))
    assert news[0]["available_at"] >= news[0]["published_at"]
    assert not news[0]["availability_proxy"]
    assert adapter.macro("SYN", date(2020, 2, 1))["count"] == 1
