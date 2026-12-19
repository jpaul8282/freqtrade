import asyncio
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from sqlalchemy import DateTime, Integer, JSON, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

FREQTRADE_URL = os.getenv("FREQTRADE_URL", "http://freqtrade:8080")
FREQTRADE_USER = os.getenv("FREQTRADE_USER", "")
FREQTRADE_PASSWORD = os.getenv("FREQTRADE_PASSWORD", "")
DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL must be set; refusing to start with a fallback database credential")

READ_ONLY_ENDPOINTS = (
    "/api/v1/show_config",
    "/api/v1/version",
    "/api/v1/balance",
    "/api/v1/profit",
    "/api/v1/status",
    "/api/v1/count",
)


class Base(DeclarativeBase):
    pass


class Snapshot(Base):
    __tablename__ = "dashboard_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)


engine = create_async_engine(DATABASE_URL, pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if not DATABASE_URL.startswith("postgresql+asyncpg://"):
        raise RuntimeError("Production dashboard requires PostgreSQL via postgresql+asyncpg")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


app = FastAPI(
    title="Oistars Freqtrade Read-only API",
    version="0.3.0",
    description="Read-only Kraken EUR dry-run telemetry. No trading actions are exposed.",
    lifespan=lifespan,
)


async def ft_get(path: str) -> Any:
    """Fetch an allow-listed endpoint using Freqtrade's JWT login flow."""
    if path not in READ_ONLY_ENDPOINTS:
        raise HTTPException(status_code=404, detail="Endpoint is not available")
    if not FREQTRADE_USER or not FREQTRADE_PASSWORD:
        raise HTTPException(status_code=503, detail="Freqtrade API credentials are not configured")

    auth = (FREQTRADE_USER, FREQTRADE_PASSWORD)
    async with httpx.AsyncClient(
        base_url=FREQTRADE_URL.rstrip("/"),
        timeout=8.0,
    ) as client:
        try:
            login_response = await client.post("/api/v1/token/login", auth=auth)
            login_response.raise_for_status()
            access_token = login_response.json().get("access_token")
            if not access_token:
                raise HTTPException(status_code=502, detail="Freqtrade did not return an access token")

            headers = {"Authorization": f"Bearer {access_token}"}
            config_response = await client.get("/api/v1/show_config", headers=headers)
            config_response.raise_for_status()
            config = config_response.json()
            if config.get("dry_run") is not True:
                raise HTTPException(
                    status_code=409,
                    detail="Dashboard refuses a bot that is not explicitly in dry-run mode",
                )

            response = await client.get(path, headers=headers)
            response.raise_for_status()
            return response.json()
        except HTTPException:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(
                status_code=502,
                detail="Freqtrade read-only API unavailable",
            ) from exc


@app.get("/health")
async def health():
    return {"status": "ok", "mode": "read-only"}


@app.get("/api/dashboard")
async def dashboard():
    # A stopped dry-run bot is a valid safe state. Freqtrade's balance,
    # profit, status and count endpoints require the trader to be running,
    # so do not call them until the configured initial state is running.
    config, version = await asyncio.gather(
        ft_get("/api/v1/show_config"),
        ft_get("/api/v1/version"),
    )
    if str(config.get("initial_state", "stopped")).lower() == "running":
        balance, profit, status, count = await asyncio.gather(
            ft_get("/api/v1/balance"),
            ft_get("/api/v1/profit"),
            ft_get("/api/v1/status"),
            ft_get("/api/v1/count"),
        )
    else:
        balance = {}
        profit = {}
        status = []
        count = {"total": config.get("max_open_trades", 0), "current": 0}

    payload = {
        "exchange": (config.get("exchange", {}).get("name") if isinstance(config.get("exchange"), dict) else config.get("exchange")),
        "stake_currency": config.get("stake_currency"),
        "dry_run": config.get("dry_run"),
        "initial_state": config.get("initial_state", "stopped"),
        "version": version,
        "balance": balance,
        "profit": profit,
        "open_trades": status,
        "trade_count": count,
    }

    captured_at = datetime.now(timezone.utc)
    async with Session() as session:
        session.add(Snapshot(captured_at=captured_at, payload=payload))
        await session.commit()

    return {**payload, "captured_at": captured_at}


@app.get("/api/snapshots")
async def snapshots(limit: int = 48):
    bounded_limit = min(max(limit, 1), 200)
    async with Session() as session:
        result = await session.execute(
            select(Snapshot)
            .order_by(Snapshot.captured_at.desc())
            .limit(bounded_limit)
        )
        rows = result.scalars().all()
    return [
        {"id": row.id, "captured_at": row.captured_at, "payload": row.payload}
        for row in reversed(rows)
    ]
