import pytest
from fastapi import HTTPException


@pytest.mark.asyncio
async def test_non_dry_run_is_rejected(monkeypatch):
    from app import main

    monkeypatch.setattr(main, "FREQTRADE_USER", "test-user")
    monkeypatch.setattr(main, "FREQTRADE_PASSWORD", "test-password")

    class FakeResponse:
        def json(self):
            return {"dry_run": False}

        def raise_for_status(self):
            return None

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, path):
            assert path == "/api/v1/show_config"
            return FakeResponse()

    monkeypatch.setattr(main.httpx, "AsyncClient", FakeClient)
    with pytest.raises(HTTPException) as exc:
        await main.ft_get("/api/v1/balance")
    assert exc.value.status_code == 409


def test_read_only_surface_has_no_trade_routes():
    from app.main import app

    paths = {route.path for route in app.routes}
    assert "/api/dashboard" in paths
    assert "/api/snapshots" in paths
    assert not any(
        any(action in path for action in ("order", "withdraw", "force", "transfer", "payout"))
        for path in paths
    )
