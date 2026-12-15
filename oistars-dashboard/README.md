# Oistars Freqtrade dashboard

A read-only React dashboard, FastAPI telemetry adapter and PostgreSQL snapshot store for the Kraken EUR Freqtrade dry-run profile.

## Included

- Kraken spot configuration with EUR reporting and a €500 simulated wallet.
- Freqtrade starts in the **stopped** state and dry-run is locked to true.
- Example RSI strategy, mounted read-only into the Freqtrade container.
- FastAPI adapter restricted to an allow-list of Freqtrade GET endpoints.
- PostgreSQL history captured automatically from dashboard refreshes.
- React overview with balance, profit, open positions, history chart and safety status.
- Multi-stage frontend image served by Nginx; backend and Freqtrade API remain internal to the Compose network.
- CI tests for the backend and a production frontend build.

## Local review

1. Copy .env.example to .env in this directory.
2. Set a long random POSTGRES_PASSWORD.
3. Set FREQTRADE_USER and FREQTRADE_PASSWORD in .env, then set the exact same values in config_examples/config_kraken_eur_dryrun.json under api_server.username and api_server.password.
4. Replace jwt_secret_key and ws_token in that config with separate random secrets. Do not commit the secrets or the populated config.
5. From this directory run:

   docker compose -f deploy/docker-compose.yml up --build -d

6. Open http://127.0.0.1:8080. The backend health endpoint is available internally at /health.

## Safety

- Exchange key and secret are empty; no Kraken trading credentials are required for dry-run market-data simulation.
- The bot starts stopped. Do not start it until the strategy and dry-run behavior have been reviewed.
- Dashboard routes are read-only. There are no order, force-entry, force-exit, withdrawal, transfer, payout or SEPA endpoints.
- The Freqtrade API is not published to the host. The dashboard frontend is bound to localhost.
- PostgreSQL stores dashboard telemetry only; Freqtrade's own trade database remains authoritative.

## Before any shared or public deployment

This review build is not production-hardened. Add dashboard user authentication and authorization, TLS/reverse proxy, secret management, database migrations, rate limiting, audit logs, backups, monitoring and an independent security review. Do not expose the Freqtrade API publicly. Live trading and all money movement remain out of scope.
