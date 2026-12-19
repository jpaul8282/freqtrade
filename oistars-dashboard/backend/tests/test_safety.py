import pytest
from fastapi import HTTPException


@pytest.mark.asyncio
async def test_non_dry_run_is_rejected_after_jwt_auth(monkeypatch):
    from app import main

    monkeypatch.setattr(main, "FREQTRADE_USER", "test-user")
    monkeypatch.setattr(main, "FREQTRADE_PASSWORD", "test-password")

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
            assert path == "/api/v1/token/login"
            assert auth == ("test-user", "test-password")
            return FakeResponse({"access_token": "test-token"})

        async def get(self, path, headers=None):
            assert headers == {"Authorization": "Bearer test-token"}
            assert path == "/api/v1/show_config"
            return FakeResponse({"dry_run": False})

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
