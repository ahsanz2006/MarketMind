import json

import httpx
import pytest

from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.providers.adapters import Adapters
from equity.providers.http import Budget, ProviderClient


def test_quota_is_persistent(tmp_path):
    path = tmp_path / "budget.sqlite"
    Budget(path).consume("synthetic", 1, 0)
    with pytest.raises(EquityError, match="budget"):
        Budget(path).consume("synthetic", 1, 0)


def test_permanent_auth_failure_not_retried_or_leaked(tmp_path):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(401, json={"secret": "SYNTHETIC_TEST_SECRET"})

    client = ProviderClient(Budget(tmp_path / "quota"), httpx.MockTransport(handler))
    with pytest.raises(EquityError) as error:
        client.get_json(
            "test",
            "https://api.stlouisfed.org/fred/series/observations",
            params={"api_key": "SYNTHETIC_TEST_SECRET"},
        )
    assert len(calls) == 1 and "SYNTHETIC_TEST_SECRET" not in str(error.value)


def test_retry_after_and_json_schema(tmp_path, monkeypatch):
    calls = []

    def handler(request):
        calls.append(1)
        return (
            httpx.Response(429, headers={"Retry-After": "0"})
            if len(calls) == 1
            else httpx.Response(200, json={"ok": True})
        )

    monkeypatch.setattr("equity.providers.http.time.sleep", lambda _: None)
    client = ProviderClient(Budget(tmp_path / "quota"), httpx.MockTransport(handler))
    assert client.get_json("test", "https://data.sec.gov/synthetic", spacing=0) == {"ok": True}
    assert len(calls) == 2
    with pytest.raises(ValueError):
        client.get_json("test", "http://127.0.0.1/secret")


def test_provider_contracts_fail_without_credentials(tmp_path):
    adapters = Adapters(
        Settings(
            state_dir=tmp_path,
            sec_user_agent="",
            finnhub_api_key="",
            fred_api_key="",
            _env_file=None,
        )
    )
    with pytest.raises(ValueError):
        adapters.sec(1)
    from datetime import date

    with pytest.raises(ValueError):
        adapters.news("SYN", date(2020, 1, 1), date(2020, 1, 2))
    with pytest.raises(ValueError):
        adapters.macro("SYN", date(2020, 1, 1))
    assert "secret" not in json.dumps(adapters.settings.model_dump(mode="json"))


def test_invalid_json_and_long_retry_fail_safely(tmp_path):
    client = ProviderClient(
        Budget(tmp_path / "badjson"),
        httpx.MockTransport(lambda _: httpx.Response(200, content=b"not JSON")),
    )
    with pytest.raises(EquityError, match="invalid JSON"):
        client.get_json("synthetic", "https://data.sec.gov/fixture", spacing=0)
    client = ProviderClient(
        Budget(tmp_path / "retry"),
        httpx.MockTransport(lambda _: httpx.Response(429, headers={"Retry-After": "3600"})),
    )
    with pytest.raises(EquityError, match="later retry"):
        client.get_json("synthetic", "https://data.sec.gov/fixture", spacing=0)


def test_unverified_live_instrument_currency_rejected(tmp_path):
    from datetime import date

    adapter = Adapters(Settings(state_dir=tmp_path))
    with pytest.raises(ValueError, match="currency mapping"):
        adapter.prices("AAPL.MX", date(2020, 1, 1), date(2020, 1, 2))
