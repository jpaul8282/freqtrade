# Oistars Freqtrade dashboard (review build)

A read-only FastAPI adapter, PostgreSQL snapshot store and React dashboard for the Kraken EUR Freqtrade dry-run profile.

## Safety defaults
- The Freqtrade config sets `dry_run: true`, `initial_state: stopped`, empty Kraken credentials and `force_entry_enable: false`.
- API adapter calls only GET endpoints and rejects a bot whose config does not explicitly report dry-run.
- No order, force-entry/exit, withdrawal, transfer or SEPA routes are implemented.
- PostgreSQL stores dashboard snapshots only; Freqtrade's own trade database remains authoritative.
- Compose publishes backend and frontend on localhost only. Change credentials before any shared environment.

## Local review
From this directory run `docker compose -f deploy/docker-compose.yml up --build`. Open the Vite dashboard at http://127.0.0.1:5173 and API health at http://127.0.0.1:8000/health.

Set strong `POSTGRES_PASSWORD`, `FREQTRADE_USER` and `FREQTRADE_PASSWORD` in an untracked .env file before starting. Configure matching API credentials in the Freqtrade JSON using secrets, not committed values.

## Before deployment
Add authentication/authorization for dashboard users, TLS/reverse proxy, secret manager, database migrations, rate limiting, audit logs, backups, monitoring and security review. Do not expose the Freqtrade API publicly. This is not a production-ready financial execution system.
