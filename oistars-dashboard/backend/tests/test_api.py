import asyncio

import pytest
from fastapi import HTTPException

from app import main


def test_health_endpoint():
    assert asyncio.run(main.health()) == {"status": "ok"}


@pytest.mark.asyncio
async def test_freqtrade_client_rejects_non_dry_run(monkeypatch):
    class FakeResponse:
        def json(self):
            return {"dry_run": False}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, path):
            return FakeResponse()

    monkeypatch.setattr(main.httpx, "AsyncClient", FakeClient)
    with pytest.raises(HTTPException) as exc:
        await main.ft_get("/api/v1/balance")
    assert exc.value.status_code == 409
