import asyncio
import hashlib
import hmac
import json
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal
from uuid import uuid4

import httpx
from fastapi import FastAPI, Header, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import DateTime, Integer, JSON, String, Text, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

FREQTRADE_URL = os.getenv("FREQTRADE_URL", "http://freqtrade:8080")
FREQTRADE_USER = os.getenv("FREQTRADE_USER", "")
FREQTRADE_PASSWORD = os.getenv("FREQTRADE_PASSWORD", "")
DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL must be set; refusing to start with a fallback database credential")

PROPOSER_TOKEN = os.getenv("APPROVAL_PROPOSER_TOKEN", "")
APPROVER_TOKEN = os.getenv("APPROVAL_APPROVER_TOKEN", "")
PROPOSER_ID = os.getenv("APPROVAL_PROPOSER_ID", "proposal-operator")
APPROVER_ID = os.getenv("APPROVAL_APPROVER_ID", "approval-operator")

# Deliberately hard-disabled: this service has no executor and no money-movement routes.
LIVE_TRADING_ENABLED = False
LIVE_WITHDRAWALS_ENABLED = False
LIVE_TRANSFERS_ENABLED = False
READ_ONLY_ENDPOINTS = (
    "/api/v1/show_config", "/api/v1/version", "/api/v1/balance",
    "/api/v1/profit", "/api/v1/status", "/api/v1/count",
)


class Base(DeclarativeBase):
    pass


class Snapshot(Base):
    __tablename__ = "dashboard_snapshots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class Proposal(Base):
    __tablename__ = "operation_proposals"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    operation_type: Mapped[str] = mapped_column(String(24), index=True)
    amount: Mapped[str] = mapped_column(String(64))
    currency: Mapped[str] = mapped_column(String(16))
    asset: Mapped[str] = mapped_column(String(24))
    market_pair: Mapped[str | None] = mapped_column(String(32), nullable=True)
    destination_label: Mapped[str | None] = mapped_column(String(160), nullable=True)
    network: Mapped[str | None] = mapped_column(String(64), nullable=True)
    memo: Mapped[str | None] = mapped_column(String(160), nullable=True)
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), index=True, default="PENDING_APPROVAL")
    proposer_id: Mapped[str] = mapped_column(String(80))
    approver_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class ApprovalAudit(Base):
    __tablename__ = "approval_audit_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    proposal_id: Mapped[str] = mapped_column(String(36), index=True)
    event_type: Mapped[str] = mapped_column(String(32))
    actor_id: Mapped[str] = mapped_column(String(80))
    event_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    details: Mapped[dict[str, Any]] = mapped_column(JSON)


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
    title="Oistars Freqtrade API",
    version="0.4.0",
    description="Read-only Kraken EUR telemetry plus non-executable proposal and approval records.",
    lifespan=lifespan,
)


class ProposalIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation_type: Literal["TRADE", "WITHDRAWAL", "SEPA_TRANSFER"]
    amount: Decimal = Field(gt=0, max_digits=24, decimal_places=8)
    currency: str = Field(min_length=2, max_length=16, pattern=r"^[A-Z0-9]{2,16}$")
    asset: str = Field(min_length=2, max_length=24, pattern=r"^[A-Z0-9]{2,24}$")
    market_pair: str | None = Field(default=None, max_length=32, pattern=r"^[A-Z0-9]+/[A-Z0-9]+$")
    destination_label: str | None = Field(default=None, max_length=160)
    network: str | None = Field(default=None, max_length=64)
    memo: str | None = Field(default=None, max_length=160)
    reason: str = Field(min_length=8, max_length=1000)
    idempotency_key: str = Field(min_length=16, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")

    @model_validator(mode="after")
    def operation_details(self):
        if self.operation_type == "TRADE" and not self.market_pair:
            raise ValueError("market_pair is required for a trade proposal")
        if self.operation_type in {"WITHDRAWAL", "SEPA_TRANSFER"} and not self.destination_label:
            raise ValueError("destination_label is required for a money-movement proposal")
        if self.operation_type == "WITHDRAWAL" and not self.network:
            raise ValueError("network is required for a withdrawal proposal")
        if self.operation_type == "SEPA_TRANSFER" and self.currency != "EUR":
            raise ValueError("SEPA transfer proposals must use EUR")
        return self


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str = Field(default="", max_length=1000)


def _token_actor(token: str | None, allowed: Literal["proposer", "approver", "either"] = "either") -> str:
    if not token:
        raise HTTPException(status_code=401, detail="Operator token required")
    if PROPOSER_TOKEN and APPROVER_TOKEN and hmac.compare_digest(PROPOSER_TOKEN, APPROVER_TOKEN):
        raise HTTPException(status_code=503, detail="Proposal and approver tokens must be different")
    if allowed in ("proposer", "either") and PROPOSER_TOKEN and hmac.compare_digest(token, PROPOSER_TOKEN):
        return PROPOSER_ID
    if allowed in ("approver", "either") and APPROVER_TOKEN and hmac.compare_digest(token, APPROVER_TOKEN):
        return APPROVER_ID
    raise HTTPException(status_code=403, detail="Token is not authorized for this action")


def _proposal_dict(p: Proposal) -> dict[str, Any]:
    return {
        "id": p.id, "operation_type": p.operation_type, "amount": p.amount,
        "currency": p.currency, "asset": p.asset, "market_pair": p.market_pair,
        "destination_label": p.destination_label, "network": p.network, "memo": p.memo,
        "reason": p.reason, "status": p.status, "proposer_id": p.proposer_id,
        "approver_id": p.approver_id, "idempotency_key": p.idempotency_key,
        "request_hash": p.request_hash, "created_at": p.created_at,
        "reviewed_at": p.reviewed_at, "review_note": p.review_note,
        "executable": False,
    }


def _request_payload(body: ProposalIn) -> dict[str, Any]:
    return {
        "operation_type": body.operation_type, "amount": format(body.amount, "f"),
        "currency": body.currency, "asset": body.asset, "market_pair": body.market_pair,
        "destination_label": body.destination_label, "network": body.network,
        "memo": body.memo, "reason": body.reason,
    }


def _request_hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _audit(session, proposal: Proposal, event_type: str, actor: str, details: dict[str, Any] | None = None):
    session.add(ApprovalAudit(
        proposal_id=proposal.id, event_type=event_type, actor_id=actor,
        request_hash=proposal.request_hash, details=details or {},
    ))


async def ft_get(path: str) -> Any:
    if path not in READ_ONLY_ENDPOINTS:
        raise HTTPException(status_code=404, detail="Endpoint is not available")
    if not FREQTRADE_USER or not FREQTRADE_PASSWORD:
        raise HTTPException(status_code=503, detail="Freqtrade API credentials are not configured")
    async with httpx.AsyncClient(base_url=FREQTRADE_URL.rstrip("/"), timeout=8.0) as client:
        try:
            login = await client.post("/api/v1/token/login", auth=(FREQTRADE_USER, FREQTRADE_PASSWORD))
            login.raise_for_status()
            access_token = login.json().get("access_token")
            if not access_token:
                raise HTTPException(status_code=502, detail="Freqtrade did not return an access token")
            headers = {"Authorization": f"Bearer {access_token}"}
            config_response = await client.get("/api/v1/show_config", headers=headers)
            config_response.raise_for_status()
            if config_response.json().get("dry_run") is not True:
                raise HTTPException(status_code=409, detail="Dashboard refuses a bot that is not explicitly in dry-run mode")
            response = await client.get(path, headers=headers)
            response.raise_for_status()
            return response.json()
        except HTTPException:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(status_code=502, detail="Freqtrade read-only API unavailable") from exc


@app.get("/health")
async def health():
    return {"status": "ok", "mode": "read-only"}


@app.get("/api/safety")
async def safety():
    return {
        "dry_run_required": True, "live_trading_enabled": LIVE_TRADING_ENABLED,
        "live_withdrawals_enabled": LIVE_WITHDRAWALS_ENABLED,
        "live_transfers_enabled": LIVE_TRANSFERS_ENABLED,
        "proposal_execution_available": False,
    }


@app.post("/api/proposals", status_code=201)
async def create_proposal(body: ProposalIn, x_operator_token: str | None = Header(default=None)):
    actor = _token_actor(x_operator_token, "proposer")
    payload = _request_payload(body)
    digest = _request_hash(payload)
    async with Session() as session:
        existing = await session.scalar(select(Proposal).where(Proposal.idempotency_key == body.idempotency_key))
        if existing:
            if existing.request_hash != digest:
                raise HTTPException(status_code=409, detail="Idempotency key already used for a different request")
            return _proposal_dict(existing)
        proposal = Proposal(
            id=str(uuid4()), **payload, status="PENDING_APPROVAL", proposer_id=actor,
            idempotency_key=body.idempotency_key, request_hash=digest,
        )
        session.add(proposal)
        _audit(session, proposal, "PROPOSED", actor, {"status": "PENDING_APPROVAL"})
        await session.commit()
        await session.refresh(proposal)
        return _proposal_dict(proposal)


@app.get("/api/proposals")
async def list_proposals(
    status: str | None = Query(default=None, pattern=r"^(PENDING_APPROVAL|APPROVED_NOT_EXECUTABLE|REJECTED)$"),
    limit: int = Query(default=50, ge=1, le=200),
    x_operator_token: str | None = Header(default=None),
):
    _token_actor(x_operator_token, "either")
    async with Session() as session:
        stmt = select(Proposal).order_by(Proposal.created_at.desc()).limit(limit)
        if status:
            stmt = stmt.where(Proposal.status == status)
        rows = (await session.execute(stmt)).scalars().all()
        return [_proposal_dict(p) for p in rows]


@app.post("/api/proposals/{proposal_id}/approve")
async def approve_proposal(proposal_id: str, body: ReviewIn, x_operator_token: str | None = Header(default=None)):
    actor = _token_actor(x_operator_token, "approver")
    async with Session() as session:
        proposal = await session.get(Proposal, proposal_id)
        if not proposal:
            raise HTTPException(status_code=404, detail="Proposal not found")
        if proposal.status != "PENDING_APPROVAL":
            raise HTTPException(status_code=409, detail="Only pending proposals can be reviewed")
        if proposal.proposer_id == actor:
            raise HTTPException(status_code=403, detail="Four-eyes rule: proposer cannot approve their own proposal")
        proposal.status = "APPROVED_NOT_EXECUTABLE"
        proposal.approver_id = actor
        proposal.reviewed_at = datetime.now(timezone.utc)
        proposal.review_note = body.note
        _audit(session, proposal, "APPROVED_NOT_EXECUTABLE", actor, {"note": body.note, "execution": "not_available"})
        await session.commit()
        await session.refresh(proposal)
        return _proposal_dict(proposal)


@app.post("/api/proposals/{proposal_id}/reject")
async def reject_proposal(proposal_id: str, body: ReviewIn, x_operator_token: str | None = Header(default=None)):
    actor = _token_actor(x_operator_token, "approver")
    async with Session() as session:
        proposal = await session.get(Proposal, proposal_id)
        if not proposal:
            raise HTTPException(status_code=404, detail="Proposal not found")
        if proposal.status != "PENDING_APPROVAL":
            raise HTTPException(status_code=409, detail="Only pending proposals can be reviewed")
        if proposal.proposer_id == actor:
            raise HTTPException(status_code=403, detail="Four-eyes rule: proposer cannot review their own proposal")
        proposal.status = "REJECTED"
        proposal.approver_id = actor
        proposal.reviewed_at = datetime.now(timezone.utc)
        proposal.review_note = body.note
        _audit(session, proposal, "REJECTED", actor, {"note": body.note})
        await session.commit()
        await session.refresh(proposal)
        return _proposal_dict(proposal)


@app.get("/api/proposals/{proposal_id}/audit")
async def proposal_audit(proposal_id: str, x_operator_token: str | None = Header(default=None)):
    _token_actor(x_operator_token, "either")
    async with Session() as session:
        proposal = await session.get(Proposal, proposal_id)
        if not proposal:
            raise HTTPException(status_code=404, detail="Proposal not found")
        events = (await session.execute(
            select(ApprovalAudit).where(ApprovalAudit.proposal_id == proposal_id).order_by(ApprovalAudit.event_at.asc())
        )).scalars().all()
        return [{
            "event_type": e.event_type, "actor_id": e.actor_id, "event_at": e.event_at,
            "request_hash": e.request_hash, "details": e.details,
        } for e in events]


@app.get("/api/dashboard")
async def dashboard():
    config, version = await asyncio.gather(ft_get("/api/v1/show_config"), ft_get("/api/v1/version"))
    if str(config.get("initial_state", "stopped")).lower() == "running":
        balance, profit, status, count = await asyncio.gather(
            ft_get("/api/v1/balance"), ft_get("/api/v1/profit"),
            ft_get("/api/v1/status"), ft_get("/api/v1/count"),
        )
    else:
        balance, profit, status = {}, {}, []
        count = {"total": config.get("max_open_trades", 0), "current": 0}
    exchange = config.get("exchange", {})
    payload = {
        "exchange": exchange.get("name") if isinstance(exchange, dict) else exchange,
        "stake_currency": config.get("stake_currency"), "dry_run": config.get("dry_run"),
        "initial_state": config.get("initial_state", "stopped"), "version": version,
        "balance": balance, "profit": profit, "open_trades": status, "trade_count": count,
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
        result = await session.execute(select(Snapshot).order_by(Snapshot.captured_at.desc()).limit(bounded_limit))
        rows = result.scalars().all()
    return [{"id": row.id, "captured_at": row.captured_at, "payload": row.payload} for row in reversed(rows)]
