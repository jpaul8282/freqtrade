import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy import DateTime, Float, Integer, JSON, String
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

FREQTRADE_URL = os.getenv("FREQTRADE_URL", "http://freqtrade:8080")
FREQTRADE_USER = os.getenv("FREQTRADE_USER", "")
FREQTRADE_PASSWORD = os.getenv("FREQTRADE_PASSWORD", "")
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://oistars:oistars@db:5432/oistars")

@asynccontextmanager
async def lifespan(_: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield

app = FastAPI(title="Oistars Freqtrade Read-only API", version="0.1.0", lifespan=lifespan)

class Base(DeclarativeBase):
    pass

class Snapshot(Base):
    __tablename__ = "dashboard_snapshots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)

engine = create_async_engine(DATABASE_URL, pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False)

class SnapshotIn(BaseModel):
    payload: dict[str, Any]

async def ft_get(path: str) -> Any:
    auth = (FREQTRADE_USER, FREQTRADE_PASSWORD)
    async with httpx.AsyncClient(base_url=FREQTRADE_URL, auth=auth, timeout=8.0) as client:
        try:
            config = (await client.get("/api/v1/show_config")).json()
            if config.get("dry_run") is not True:
                raise HTTPException(status_code=409, detail="Dashboard refuses non-dry-run bot")
            response = await client.get(path)
            response.raise_for_status()
            return response.json()
        except HTTPException:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(status_code=502, detail="Freqtrade read-only API unavailable") from exc

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/api/dashboard")
async def dashboard():
    config, version, balance, profit, status, count = await __import__("asyncio").gather(
        ft_get("/api/v1/show_config"), ft_get("/api/v1/version"),
        ft_get("/api/v1/balance"), ft_get("/api/v1/profit"),
        ft_get("/api/v1/status"), ft_get("/api/v1/count")
    )
    return {"exchange": config.get("exchange", {}).get("name"), "stake_currency": config.get("stake_currency"),
            "dry_run": config.get("dry_run"), "version": version, "balance": balance,
            "profit": profit, "open_trades": status, "trade_count": count}

@app.post("/api/snapshots", status_code=201)
async def save_snapshot(body: SnapshotIn):
    async with Session() as session:
        row = Snapshot(payload=body.payload)
        session.add(row)
        await session.commit()
        await session.refresh(row)
        return {"id": row.id, "captured_at": row.captured_at}

@app.get("/api/snapshots")
async def snapshots(limit: int = 50):
    from sqlalchemy import select
    async with Session() as session:
        rows = (await session.execute(select(Snapshot).order_by(Snapshot.id.desc()).limit(min(max(limit, 1), 200)))).scalars().all()
        return [{"id": r.id, "captured_at": r.captured_at, "payload": r.payload} for r in rows]
