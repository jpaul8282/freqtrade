import asyncio
import os
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/test")

import pytest
from fastapi import HTTPException
from app import main


def test_health_endpoint():
    assert asyncio.run(main.health()) == {"status": "ok", "mode": "read-only"}


def test_proposal_validation_requires_trade_pair_and_transfer_recipient():
    with pytest.raises(Exception):
        main.ProposalIn(operation_type="TRADE", amount="10", currency="EUR", asset="BTC", reason="testing proposal", idempotency_key="test-key-12345678")
    with pytest.raises(Exception):
        main.ProposalIn(operation_type="SEPA_TRANSFER", amount="10", currency="USD", asset="EUR", destination_label="Bank beneficiary", reason="testing proposal", idempotency_key="test-key-12345678")


def test_request_hash_is_stable_and_bound_to_details():
    one = {"operation_type": "SEPA_TRANSFER", "amount": "10", "currency": "EUR", "asset": "EUR", "destination_label": "Known beneficiary"}
    two = {"destination_label": "Different beneficiary", "asset": "EUR", "currency": "EUR", "amount": "10", "operation_type": "SEPA_TRANSFER"}
    assert main._request_hash(one) != main._request_hash(two)
    assert main._request_hash(one) == main._request_hash(dict(reversed(list(one.items()))))


def test_live_capabilities_and_execution_are_hard_disabled():
    safety = asyncio.run(main.safety())
    assert safety == {
        "dry_run_required": True, "live_trading_enabled": False,
        "live_withdrawals_enabled": False, "live_transfers_enabled": False,
        "proposal_execution_available": False,
    }


def test_proposer_cannot_use_approver_identity(monkeypatch):
    monkeypatch.setattr(main, "PROPOSER_TOKEN", "proposal-secret")
    monkeypatch.setattr(main, "APPROVER_TOKEN", "approval-secret")
    monkeypatch.setattr(main, "PROPOSER_ID", "alice")
    monkeypatch.setattr(main, "APPROVER_ID", "bob")
    assert main._token_actor("proposal-secret", "proposer") == "alice"
    assert main._token_actor("approval-secret", "approver") == "bob"
    with pytest.raises(HTTPException) as exc:
        main._token_actor("proposal-secret", "approver")
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_four_eyes_rule_and_pending_only_transition(monkeypatch):
    class FakeSession:
        def __init__(self):
            self.proposal = main.Proposal(
                id="proposal-id", operation_type="TRADE", amount="25", currency="EUR",
                asset="BTC", market_pair="BTC/EUR", destination_label=None, network=None,
                memo=None, reason="test proposal", status="PENDING_APPROVAL",
                proposer_id="alice", approver_id=None, idempotency_key="key-1234567890123456",
                request_hash="a" * 64, created_at=main.datetime.now(main.timezone.utc),
            )
        async def __aenter__(self): return self
        async def __aexit__(self, *args): return None
        async def get(self, model, key): return self.proposal if key == "proposal-id" else None
        def add(self, event): self.event = event
        async def commit(self): return None
        async def refresh(self, proposal): return None

    fake = FakeSession()
    monkeypatch.setattr(main, "Session", lambda: fake)
    monkeypatch.setattr(main, "APPROVER_TOKEN", "approval-secret")
    monkeypatch.setattr(main, "APPROVER_ID", "alice")
    with pytest.raises(HTTPException) as exc:
        await main.approve_proposal("proposal-id", main.ReviewIn(note="reviewed"), "approval-secret")
    assert exc.value.status_code == 403
    monkeypatch.setattr(main, "APPROVER_ID", "bob")
    result = await main.approve_proposal("proposal-id", main.ReviewIn(note="reviewed"), "approval-secret")
    assert result["status"] == "APPROVED_NOT_EXECUTABLE"
    assert result["executable"] is False
    with pytest.raises(HTTPException) as exc:
        await main.approve_proposal("proposal-id", main.ReviewIn(note="duplicate"), "approval-secret")
    assert exc.value.status_code == 409

 
def test_no_execution_or_money_movement_routes_are_registered():
    paths = {route.path for route in main.app.routes}
    assert not any(any(term in path.lower() for term in ("execute", "withdraw", "transfer", "payout", "forcebuy", "force_sell")) for path in paths)
    assert "/api/proposals/{proposal_id}/approve" in paths
    assert "/api/proposals/{proposal_id}/reject" in paths


def test_identical_operator_tokens_fail_closed(monkeypatch):
    monkeypatch.setattr(main, "PROPOSER_TOKEN", "same-secret")
    monkeypatch.setattr(main, "APPROVER_TOKEN", "same-secret")
    with pytest.raises(HTTPException) as exc:
        main._token_actor("same-secret", "either")
    assert exc.value.status_code == 503
