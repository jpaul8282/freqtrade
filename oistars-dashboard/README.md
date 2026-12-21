# Oistars Freqtrade dashboard

Read-only React dashboard, FastAPI telemetry adapter and PostgreSQL snapshot store for the Kraken EUR Freqtrade dry-run profile.

## Included

- Kraken spot, EUR reporting, €500 simulated wallet, no exchange API keys, dry-run enabled and initial state stopped.
- Example RSI strategy, mounted read-only into Freqtrade.
- FastAPI adapter restricted to an allow-list of Freqtrade GET endpoints. It refuses to return dashboard data unless Freqtrade explicitly reports dry-run mode.
- PostgreSQL telemetry snapshots, React account overview and Nginx frontend.
- Proposal queue for trade, withdrawal and SEPA-transfer review records, with separate proposer/approver tokens, four-eyes review, idempotency keys and audit events. Approved records are explicitly non-executable; no executor or money-movement integration is present.
- Environment-based Freqtrade API credentials. Secrets are not stored in the committed JSON configuration.
- Docker Compose health checks and a GitHub Actions Compose smoke test.
- Optional DigitalOcean Caddy overlay with HTTPS and HTTP Basic Authentication.

## Local Docker Compose validation

Requirements: Docker Engine and the Docker Compose v2 plugin.

1. Copy the example environment and generate independent random secrets:

   ```bash
   cd oistars-dashboard
   cp .env.example .env
   openssl rand -hex 32
   ```

2. Set unique values for `POSTGRES_PASSWORD`, `FREQTRADE_API_PASSWORD`, `FREQTRADE_JWT_SECRET`, and `FREQTRADE_WS_TOKEN`. Also generate two different random secrets for `APPROVAL_PROPOSER_TOKEN` and `APPROVAL_APPROVER_TOKEN`, and set distinct operator IDs. The proposal and approval tokens must never be the same. Set `FREQTRADE_API_USER` to a unique username. These values are read by Compose and injected into Freqtrade using its `FREQTRADE__...` configuration environment variables. Do not edit the tracked JSON to add secrets.

3. Validate and start the complete stack:

   ```bash
   docker compose --env-file .env -f deploy/docker-compose.yml config -q
   docker compose --env-file .env -f deploy/docker-compose.yml up --build -d
   docker compose --env-file .env -f deploy/docker-compose.yml ps
   ```

4. Check the frontend and backend health routes:

   ```bash
   curl -fsS http://127.0.0.1:8080/health
   curl -fsS http://127.0.0.1:8080/api/dashboard
   ```

   The dashboard API check confirms that Freqtrade is reachable and reports `dry_run: true`. First startup may take a little while while Freqtrade loads exchange markets.

5. Stop the stack:

   ```bash
   docker compose --env-file .env -f deploy/docker-compose.yml down
   ```

   Add `-v` only if you intentionally want to delete the local PostgreSQL and Freqtrade data volumes.

## Proposal and approval queue

The React dashboard includes a proposal form and review queue. The proposal token can submit records; the independent approver token can approve or reject pending records. The API binds actor identity to the token configured in the private `.env` file; it does not trust a client-supplied identity. A proposer cannot approve their own proposal. Reusing an idempotency key with changed request details is rejected. Every proposal and review adds an audit event.

Endpoints: `POST /api/proposals`, `GET /api/proposals`, `POST /api/proposals/{id}/approve`, `POST /api/proposals/{id}/reject`, and `GET /api/proposals/{id}/audit`. `GET /api/safety` reports the disabled capability state. There is deliberately no execute, order, withdrawal, transfer, payout or SEPA execution endpoint. `APPROVED_NOT_EXECUTABLE` means review recorded only; it is not an authorization to send funds or submit an order.

Enter the two operator tokens in the queue UI only when needed. They remain in page memory and are not written to local storage. Do not share them or put them in the Git repository. The Caddy dashboard password is a separate access layer, not a substitute for individual operator authentication.

## DigitalOcean Droplet deployment preparation

This repository includes an optional Caddy overlay. It adds HTTPS and a password gate in front of the dashboard; PostgreSQL, FastAPI and the Freqtrade API remain private on the Compose network. The frontend's port 8080 binding remains localhost-only.

### 1. Create the Droplet

Recommended starting point for this single-host stack: Ubuntu 24.04 LTS, 2 vCPU and 4 GB RAM, with DigitalOcean backups, monitoring, IPv6 and a VPC enabled. Use a dedicated tag such as `oistars-trading-dashboard`. Select an SSH public key at creation; do not enable password-based root login.

Create a non-root sudo operator account, restrict SSH to your trusted source IP in the DigitalOcean Cloud Firewall, and allow inbound TCP 80/443 for HTTPS. Do not open 5432, 8000, 8080 or the Freqtrade API port to the public internet. Keep outbound connectivity enabled for package updates and Kraken public market data.

### 2. Install Docker

Install Docker Engine and the Compose v2 plugin from Docker's official Ubuntu instructions. Keep the host updated and enable unattended security updates. Configure UFW as a host-level secondary control, allowing SSH from your trusted IP plus TCP 80/443, then enable it only after confirming the SSH allow rule. **Do not rely on UFW alone:** Docker-published container ports can bypass UFW filtering; enforce the public allow-list with the DigitalOcean Cloud Firewall and never publish database, backend or Freqtrade ports.

### 3. DNS and secrets

Create an A record for `DASHBOARD_DOMAIN` pointing to the Droplet IPv4 address. Add an AAAA record only if IPv6 is configured and reachable. Copy this repository branch to the server and create the private `.env` file; never commit or paste secrets into GitHub.

Generate the Caddy password hash on the server:

```bash
docker run --rm caddy:2-alpine caddy hash-password --plaintext
```

Enter the requested dashboard password interactively. Put the resulting hash in `DASHBOARD_PASSWORD_HASH` in single quotes. Set `ACME_EMAIL` to an address that receives certificate-expiry notices. Choose long independent random values for all database and Freqtrade API/JWT/WebSocket secrets.

### 4. Validate and start behind HTTPS

From the `oistars-dashboard` directory:

```bash
docker compose --env-file .env \
  -f deploy/docker-compose.yml \
  -f deploy/docker-compose.digitalocean.yml config -q

docker compose --env-file .env \
  -f deploy/docker-compose.yml \
  -f deploy/docker-compose.digitalocean.yml up --build -d

docker compose --env-file .env \
  -f deploy/docker-compose.yml \
  -f deploy/docker-compose.digitalocean.yml ps
```

After DNS has propagated and ports 80/443 are reachable, Caddy obtains and renews the TLS certificate. Open `https://DASHBOARD_DOMAIN`; the browser will request the dashboard username and password. Keep SSH available for administration.

## Safety and production gate

- Bot stays stopped; `dry_run` is true; Kraken key and secret are empty.
- No dashboard order, force-entry, force-exit, withdrawal, transfer, payout or SEPA routes exist.
- Freqtrade API is internal-only; PostgreSQL has no published host port; frontend is bound to localhost and reached publicly only through Caddy.
- Caddy protects the dashboard with HTTPS and Basic Authentication. For multiple users or public business use, replace this with an identity-aware access gateway and stronger application-level authorization.
- Before using this with real funds or making it a production financial service, require independent security review, database migrations, tested encrypted backups and restore drills, monitoring/alerts, audit logging, rate limiting, dependency/image scanning, and a formal operational runbook. Do not change dry-run mode or add money-movement capabilities as part of this deployment.
