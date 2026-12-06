"""SYNTHETIC provider responses; no external API calls or real credentials."""

import httpx
import pytest

from equity.core.config import Settings
from equity.core.errors import EquityError
from equity.providers.adapters import Adapters
from equity.providers.http import Budget, ProviderClient


def test_sec_headers_timeout_and_shared_cache(tmp_path):
    seen = []

    def handler(request):
        seen.append(request)
        assert request.headers["user-agent"] == "Synthetic test@example.invalid"
        assert request.headers["accept-encoding"] == "gzip, deflate"
        assert request.extensions["timeout"]["read"] == 7
        return httpx.Response(200, json={"facts": {}})

    budget = Budget(tmp_path / "state.sqlite")
    settings = Settings(sec_user_agent="Synthetic test@example.invalid", _env_file=None)
    for _ in range(2):
        adapter = Adapters(
            settings,
            ProviderClient(budget, httpx.MockTransport(handler), timeout=7, cache_seconds=60),
        )
        assert adapter.sec(1) == {"facts": {}}
    assert len(seen) == 1
    assert "sec_user_agent" not in settings.model_dump()


def test_failure_circuit_stops_repeated_rejections(tmp_path):
    seen = []

    def handler(request):
        seen.append(1)
        return httpx.Response(403)

    for code in ("provider_rejected", "provider_circuit_open"):
        client = ProviderClient(Budget(tmp_path / "state"), httpx.MockTransport(handler))
        with pytest.raises(EquityError) as error:
            client.get_json("sec", "https://data.sec.gov/synthetic", spacing=0)
        assert error.value.code == code
    assert len(seen) == 1


def test_budget_shares_sec_slots_between_workers(tmp_path, monkeypatch):
    monkeypatch.setattr("equity.providers.http.time.time", lambda: 1000.0)
    first = Budget(tmp_path / "state")
    second = Budget(tmp_path / "state")
    assert first.consume("sec", 100, 0.4) == 0
    assert second.consume("sec", 100, 0.4) == pytest.approx(0.4)
    assert first.consume("sec", 100, 0.4) == pytest.approx(0.8)


def test_timeout_is_bounded_and_sanitized(tmp_path, monkeypatch):
    monkeypatch.setattr("equity.providers.http.time.sleep", lambda _: None)

    def handler(request):
        raise httpx.ReadTimeout("SYNTHETIC credential-bearing error")

    client = ProviderClient(Budget(tmp_path / "state"), httpx.MockTransport(handler))
    with pytest.raises(EquityError) as error:
        client.get_json("sec", "https://data.sec.gov/synthetic", spacing=0)
    assert error.value.code == "provider_network"
    assert "credential" not in str(error.value)
