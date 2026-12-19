import asyncio

import pytest
from fastapi import HTTPException

from app import main


def test_health_endpoint():
    assert asyncio.run(main.health()) == {"status": "ok", "mode": "read-only"}


@pytest.mark.asyncio
async def test_freqtrade_client_uses_jwt_and_rejects_non_dry_run(monkeypatch):
    monkeypatch.setattr(main, "FREQTRADE_USER", "test-user")
    monkeypatch.setattr(main, "FREQTRADE_PASSWORD", "test-password")
    calls = []

    class FakeResponse:
        def __init__(self, payload):
            self.payload = payload

        def json(self):
            return self.payload

        def raise_for_status(self):
            return None

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, path, auth=None):
            calls.append(("POST", path, auth))
            return FakeResponse({"access_token": "test-token"})

        async def get(self, path, headers=None):
            calls.append(("GET", path, headers))
            return FakeResponse({"dry_run": False})

    monkeypatch.setattr(main.httpx, "AsyncClient", FakeClient)
    with pytest.raises(HTTPException) as exc:
        await main.ft_get("/api/v1/balance")
    assert exc.value.status_code == 409
    assert calls[0] == ("POST", "/api/v1/token/login", ("test-user", "test-password"))
    assert calls[1][2] == {"Authorization": "Bearer test-token"}


@pytest.mark.asyncio
async def test_stopped_dry_run_dashboard_does_not_call_trading_endpoints(monkeypatch):
    requested = []

    async def fake_ft_get(path):
        requested.append(path)
        if path == "/api/v1/show_config":
            return {
                "dry_run": True,
                "initial_state": "stopped",
                "stake_currency": "EUR",
                "exchange": "kraken",
                "max_open_trades": 3,
            }
        if path == "/api/v1/version":
            return {"version": "test"}
        raise AssertionError(f"Trading endpoint must not be called while stopped: {path}")

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        def add(self, snapshot):
            self.snapshot = snapshot

        async def commit(self):
            return None

    monkeypatch.setattr(main, "ft_get", fake_ft_get)
    monkeypatch.setattr(main, "Session", FakeSession)

    result = await main.dashboard()

    assert result["dry_run"] is True
    assert result["stake_currency"] == "EUR"
    assert result["exchange"] == "kraken"
    assert result["initial_state"] == "stopped"
    assert result["balance"] == {}
    assert result["profit"] == {}
    assert result["open_trades"] == []
    assert result["trade_count"] == {"total": 3, "current": 0}
    assert set(requested) == {"/api/v1/show_config", "/api/v1/version"}


@pytest.mark.asyncio
async def test_unknown_freqtrade_path_is_not_allowed():
    with pytest.raises(HTTPException) as exc:
        await main.ft_get("/api/v1/forcebuy")
    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_stopped_dashboard_accepts_freqtrade_exchange_as_string(monkeypatch):
    async def fake_ft_get(path):
        if path == "/api/v1/show_config":
            return {
                "dry_run": True,
                "initial_state": "stopped",
                "stake_currency": "EUR",
                "exchange": "kraken",
                "max_open_trades": 3,
            }
        if path == "/api/v1/version":
            return {"version": "test"}
        raise AssertionError(f"Unexpected endpoint: {path}")

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        def add(self, snapshot):
            self.snapshot = snapshot

        async def commit(self):
            return None

    monkeypatch.setattr(main, "ft_get", fake_ft_get)
    monkeypatch.setattr(main, "Session", FakeSession)
    result = await main.dashboard()
    assert result["exchange"] == "kraken"
    assert result["dry_run"] is True
