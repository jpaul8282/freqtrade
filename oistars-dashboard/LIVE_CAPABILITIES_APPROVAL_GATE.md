# Live-capability preparation: approval-gated design

## Decision

Prepare the application architecture for future live trading and money-movement capabilities, but do not activate them. The current deployment remains Kraken spot, EUR, `dry_run: true`, bot initially stopped, and empty exchange credentials.

This document is a design/acceptance gate. It does not enable a live executor, connect a funded Kraken API key, or create a withdrawal/transfer integration.

## Independent feature gates

The following controls must be separate, default OFF, and fail closed:

- `LIVE_TRADING_ENABLED=false`
- `LIVE_WITHDRAWALS_ENABLED=false`
- `LIVE_TRANSFERS_ENABLED=false`

A missing, malformed, or true-by-default setting must never enable a capability. The application must refuse to start a live executor unless a separate deployment approval and security review have been recorded. Enabling one capability must not enable either of the others.

## Per-operation approval workflow

1. An authenticated operator creates an operation proposal. Proposal creation must not call Kraken or Freqtrade order/money-movement endpoints.
2. The system validates the request and displays a review summary: operation type, asset/pair, amount, EUR estimate, fees, destination/recipient, network or SEPA details, and applicable limits.
3. The proposal is stored as `PENDING_APPROVAL` with a unique idempotency key and immutable request hash.
4. A second explicit confirmation is required for the exact request. Any edit to amount, pair, asset, destination, network, or fee invalidates the approval and requires a new approval.
5. The approval is recorded with operator identity, timestamp, request hash, and authentication context. High-risk transfers should require a second authorized approver (four-eyes control).
6. Only a separately enabled, reviewed executor may process an approved proposal. In this preparation phase no executor is implemented or callable; approval records remain non-executable.
7. Every state transition and external result must be audit logged. Duplicate submissions must not create duplicate orders or transfers.

## Required safeguards before any executor is built

- Separate role permissions for viewing, proposing, approving, and administering capabilities.
- Strong authentication and step-up confirmation for approvals; no shared operator credentials.
- Immutable audit trail with correlation IDs and idempotency keys.
- Configurable per-operation and daily limits, plus a global emergency kill switch.
- Withdrawal/transfer destination allow-list with cooling-off period after changes; no arbitrary destination entry at execution time.
- Explicit asset, network, chain, and memo/tag validation; reject mismatches.
- EUR-denominated pre-trade and transfer summaries, including fees and slippage estimates where available.
- Stale quote checks, balance/reserve checks, duplicate detection, and clear handling of uncertain external outcomes.
- No secrets in source control, logs, dashboard payloads, or audit events.
- Automated tests proving disabled flags reject execution, proposals cannot execute, approvals bind to immutable request hashes, and duplicate requests are idempotent.
- Independent security review, operational runbook, monitoring, encrypted backups and restore test.

## Current acceptance criteria

- [x] Current Kraken configuration is dry-run and initially stopped.
- [x] Exchange API key and secret are empty in the committed configuration.
- [x] Current dashboard adapter is read-only and has no order, withdrawal, transfer, payout, or SEPA routes.
- [ ] Add proposal/approval data model and UI without any external execution side effects.
- [ ] Add role-based access and step-up authentication.
- [ ] Add tests for fail-closed feature flags, approval binding, audit events and idempotency.
- [ ] Complete security review before considering any executor.
- [ ] Obtain a separate explicit go-live decision before any real-money executor is connected.

## Non-goals for this phase

Do not change `dry_run` to false, add funded exchange credentials, start the bot, submit an order, whitelist a real recipient, create a withdrawal, initiate a transfer, or perform a SEPA payment. No real-money action is authorized by this design document.
