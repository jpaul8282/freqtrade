# DigitalOcean deployment runbook

This is a preparation guide only. Do not deploy until the release gates below are satisfied. The application must remain Kraken EUR **dry-run**, with Freqtrade **stopped** and exchange API keys empty.

## Release gates

- [ ] The Oistars dashboard CI workflow is green on the exact commit to deploy, including all four Compose service health checks and the dashboard response assertions.
- [ ] Select and test an immutable Freqtrade image reference. Set `FREQTRADE_IMAGE` to a version tag approved for this release or, preferably, a `sha256` digest. The production Compose file intentionally refuses to start if this is missing.
- [ ] Pin the remaining production images (PostgreSQL, Caddy, Python, Node and Nginx) to reviewed version tags or digests and record the selected versions.
- [ ] Review GitHub Secret Scanning / push protection or run a full-history secret scan. If any credential was ever committed, revoke and rotate it; deleting the file alone is not sufficient.
- [ ] Confirm a tested backup and restore procedure for PostgreSQL and the Freqtrade data volume.
- [ ] Confirm SSH key access in a second session before disabling password SSH or root login.

## Suggested Droplet

- Ubuntu 24.04 LTS.
- 2 vCPU and 4 GB RAM as a starting point for the dry-run dashboard.
- Add an SSH public key at Droplet creation.
- Enable DigitalOcean monitoring and backups; keep backups separate from the Droplet.
- Reserve a stable public IPv4 address if available.

Do not put database, Freqtrade API, or backend ports on the public interface.

## Windows SSH key

In Windows PowerShell, create an Ed25519 key if you do not already have one:

```powershell
ssh-keygen -t ed25519 -a 64 -C "westerveldjp@gmail.com"
Get-Content "$env:USERPROFILE\.ssh\id_ed25519.pub" | Set-Clipboard
```

Paste the copied public key into DigitalOcean when creating the Droplet. Keep `id_ed25519` private; never upload or send the private key. Test the connection before changing SSH server settings:

```powershell
ssh root@YOUR_DROPLET_IPV4
```

After creating a non-root sudo user and confirming that user can log in with the key in a second terminal, harden SSH. Do not disable the only working access path.

## DNS

At the DNS provider for `oistars.com`, create:

- `A` record: `trading` -> the Droplet's stable public IPv4.
- Optional `AAAA` record only if IPv6 is configured and reachable on the Droplet.

Wait for DNS propagation before starting Caddy. Caddy will request and renew the TLS certificate automatically when ports 80 and 443 are reachable.

## Firewall

Apply equivalent rules in both the DigitalOcean Cloud Firewall and the Droplet firewall:

- Allow inbound TCP 22 only from trusted administrator IP addresses where practical.
- Allow inbound TCP 80 and 443 for HTTP-to-HTTPS and HTTPS.
- Deny all other inbound traffic.
- Do not open 5432 (PostgreSQL), 8000 (FastAPI), or 8080 (frontend/Freqtrade) publicly.

The base Compose file binds the frontend to loopback only. Caddy is the only service in the DigitalOcean overlay that publishes web ports.

## Host preparation

1. Update Ubuntu packages and install Docker Engine plus the Docker Compose plugin from Docker's official Ubuntu repository.
2. Create a non-root deployment user with sudo access and add it to the Docker group only if the operational risk is understood; Docker group membership is effectively root access.
3. Configure UFW with the same inbound allow-list as the cloud firewall.
4. Enable unattended security updates and time synchronization.
5. Keep SSH private-key access available and verify a second session before closing the original one.

## Configure the application

1. Clone the repository and check out `oistars/kraken-dryrun-dashboard`.
2. Review the exact commit and its successful GitHub Actions run.
3. Enter `oistars-dashboard` and copy `.env.example` to `.env`.
4. Generate separate random values for `POSTGRES_PASSWORD`, `FREQTRADE_API_PASSWORD`, `FREQTRADE_JWT_SECRET`, and `FREQTRADE_WS_TOKEN`. Use a unique API username.
5. Set `FREQTRADE_IMAGE` to the exact tested immutable image reference selected above.
6. Set `DASHBOARD_DOMAIN=trading.oistars.com` and `ACME_EMAIL=westerveldjp@gmail.com`.
7. Generate a strong unique Caddy Basic Auth password hash and set `DASHBOARD_PASSWORD_HASH`. Do not reuse the Freqtrade API password.
8. Set restrictive permissions on `.env` (`chmod 600 .env`). Never commit or upload the populated file.

Validate the merged configuration before starting:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml -f deploy/docker-compose.digitalocean.yml config -q
```

Only after all release gates are complete and the operator explicitly approves deployment, start the stack:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml -f deploy/docker-compose.digitalocean.yml up -d
docker compose --env-file .env -f deploy/docker-compose.yml -f deploy/docker-compose.digitalocean.yml ps
```

Check the public HTTPS site, Caddy certificate status, all container health states, and the dashboard's Kraken/EUR/dry-run/stopped indicators. Do not enable live trading, add exchange keys, start the bot, or enable withdrawal permissions as part of this deployment.

## Backups and operations

- Back up PostgreSQL regularly and test restores.
- Back up the `freqtrade_data` named volume and retain encrypted off-host copies.
- Keep secrets out of logs, shell history, screenshots, issue comments and chat.
- Apply OS and container image updates through a reviewed release, rerunning CI before rollout.
- Monitor disk, memory, CPU, container restarts and certificate renewal.
- Document a rollback commit and restore point before every update.
