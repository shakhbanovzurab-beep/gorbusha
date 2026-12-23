# Staging delivery

How Gorbusha reaches **https://gorbusha.tech** (F4, [plan](../../docs/plan/packages/F4-delivery-staging.md)). This directory grows step by step: the images (steps 1–2), the staging host (step 3), the release from CI (step 4), the rollback rehearsal and runbook (step 5).

## Images

| Image | Built from | Context | Runs |
|---|---|---|---|
| backend | `backend/Dockerfile` | `backend/` | every role: `api`, `ws`, `workers --queue Q`, `scheduler`, `migrate` ([backend README](../../backend/README.md#container-image)) |
| edge | `frontend/Dockerfile` | repository root | NGINX with the cabinet's static files and the configuration in `nginx/` |

CI builds both; no server builds an image (target architecture §17).

## Edge

The edge image starts from `nginxinc/nginx-unprivileged:1.30.6-alpine`: NGINX runs as uid 101 and listens on 8080 (HTTP) and 8443 (HTTPS); the host maps 80 and 443 to them. It runs with a read-only root filesystem, a `tmpfs` at `/tmp`, where the entrypoint renders the templates, and the volume `edge-buffers` at `/var/cache/nginx`: bodies and answers for slow clients go to disk there, not into the container's memory ([ADR 0115](../../docs/adr/0115-every-wait-and-buffer-is-bounded.md)).

```bash
docker buildx build -f frontend/Dockerfile --secret id=cabinet_env,src=cabinet.env -t gorbusha-edge .
```

`cabinet.env` holds the cabinet's build variables (`VITE_*`, [frontend/.env.example](../../frontend/.env.example)). Their values are public — the build puts them into the JavaScript — but the file comes as a build secret rather than build arguments, so the values stay out of the image's history and metadata; Vite reads it as `.env.production.local`. Without it the cabinet builds without Turnstile, GTM and the admin sign-in page. The build writes the hashes of the cabinet's inline scripts into the Content-Security-Policy.

| Variable | Meaning | Default |
|---|---|---|
| `GORBUSHA_SERVER_NAME` | the domain; HTTP redirects to it | — (required) |
| `GORBUSHA_TLS_CERTIFICATE`, `GORBUSHA_TLS_CERTIFICATE_KEY` | paths of the certificate chain and its key, mounted read-only | — (required) |
| `GORBUSHA_API_UPSTREAM` | the `api` process, `host:port` | `api:8000` |
| `GORBUSHA_WS_UPSTREAM` | the `ws` gateway, `host:port` | `ws:8000` |
| `GORBUSHA_CSP_STORAGE_ORIGINS` | the buckets' origins, space-separated: avatars and exports load from them | empty |
| `GORBUSHA_CSP_RTC_ORIGINS` | LiveKit's signalling, `wss://` and `https://` of `LIVEKIT_URL`, rendered from it: the room page connects to it | empty (no calls) |
| `GORBUSHA_TURN_SERVER_NAME` | LiveKit's TURN/TLS name (`turn.gorbusha.tech`): the edge's port 443 reads the TLS SNI and sends this name to an internal server that terminates TLS with the edge's certificate and passes plain TCP to LiveKit's TURN (`GORBUSHA_TURN_UPSTREAM`, `livekit:5349`, `external_tls`); everything else goes to the HTTPS edge, which takes the client's address from the PROXY protocol (meetings A14, A15) | empty (all of 443 is the HTTPS edge) |
| `GORBUSHA_RTC_SERVER_NAME` | LiveKit's signalling name (`rtc.gorbusha.tech`): a server of the HTTPS edge that passes `/rtc…` (the client's WebSocket and its validation) and `/` (LiveKit's health) to `GORBUSHA_RTC_UPSTREAM` (`livekit:7880`); LiveKit's server API `/twirp/` stays on the plane's network (meetings A15) | empty (no signalling server) |
| `GORBUSHA_ROBOTS_TAG` | `X-Robots-Tag` of every answer | `noindex, nofollow` |

What it serves:

- `/app/*`, `/store/*`, `/admin/*`, `/oauth/callback`, `/unauthorized` — the cabinet: hashed assets cached for a year, `index.html` with `no-cache`, `/app/sw.js` with `Service-Worker-Allowed: /` and no-cache for the PWA service worker ([PWA and push](../pwa.md));
- `/v1/ws/*` — the WS gateway (least_conn, handshake 5 s); `/v1/*` and `/email/*` — the API (connect 2 s, answer 30 s, one retry for idempotent methods, bodies up to 32 MB);
- `/` — a redirect to `/app/login` until the public site exists (F4-D5); every other path — 404;
- HTTP — only ACME challenges from `/var/www/acme` (certbot, F4-D7) and a 308 to HTTPS;
- `www.gorbusha.tech` — a 308 to the same path on `gorbusha.tech` (the name is in the certificate);
- every answer — the Content-Security-Policy, HSTS without subdomains, `nosniff`, the referrer and permissions policies and `X-Robots-Tag`;
- limits of §4.3 — 50 requests per second (burst 100) and 1 000 connections per client address, then 429; hashed build files under `/app/assets/` and `/app/wb/` are excluded from the request limit so a cold page load does not spend it on the cabinet's chunks;
- the client address replaces `X-Forwarded-For`, and `X-Request-ID` carries the edge's request id to the backend; the access log is JSON without query strings, which may hold tokens.

`127.0.0.1:8081/health` inside the container answers the image's health check.

## The staging host

Staging runs on the development machine (F4-D1) as the Compose project `gorbusha-staging` in `/srv/gorbusha`, owned by the user `deploy` (no password, member of `docker`). The edge publishes 80 and 443, LiveKit its media ports (below); nothing else listens outside.

| Path in `/srv/gorbusha` | What | From |
|---|---|---|
| `compose.yaml`, `deploy/pgbouncer/` | the plane | `compose.yaml`, `pgbouncer/` here |
| `.env` | images and the edge's public settings (Compose interpolation) | `render-env.py`, then the release |
| `.env.staging` | every long-running backend role's settings | `render-env.py` |
| `secrets/` | the migrator's addresses, PgBouncer's users, Qdrant's key, Valkey and cache ACLs, the cabinet's build variables, LiveKit's and egress's configuration and their Redis ACL, and the secrets generated once for staging | `render-env.py` (LiveKit's files by `livekit_files.py`) |
| `tls/shared/` | Timeweb's root, the internal CA and PgBouncer's certificate | `internal-tls.sh` |
| `tls/edge/`, `letsencrypt/`, `acme/` | the edge's certificate, certbot's state, ACME challenges | `certificate.sh` |
| `deploy/release.sh` | the deploy key's only command (owner root) | `release.sh` here |
| `releases/` | the previous images, the release history, the release lock | `release.sh` |

What runs: edge; `api` (512 MB), `ws`, workers of the four queues and `scheduler` (384 MB each), of which the kernel leaves 160 MB of every role in memory when the host runs short; one PgBouncer in front of the database; Valkey ([ADR 0126](../../docs/adr/0126-postgresql-and-valkey-hold-under-failure.md): `valkey` at 172.30.42.10 and `valkey-2` at .11, a primary and its replica, each on its own disk; three sentinels at .21–.23); the cache on the Valkey image; Qdrant; calls — `livekit`, `livekit-redis` (on the Valkey image) and `egress` (meetings A15, below). Dynamic addresses come from 172.30.42.128/25, so the fixed ones (edge .2, Valkey .10–.11, sentinels .21–.23) stay free.

**Database.** One managed PostgreSQL (Timeweb) on its own machine holds the database ([ADR 0094](../../docs/adr/0094-one-database-one-bucket-no-homes.md)). The plane reaches it over the private network: its certificate names the host `HOME_EU_DATABASE_HOST` (a `*.twc1.net` name that resolves to a public address), and `extra_hosts` of PgBouncer and `migrate` maps that name to `HOME_EU_DATABASE_PRIVATE_ADDRESS` (`192.168.0.6`), so the traffic stays private while `sslmode=verify-full` still checks the certificate against Timeweb's root `CN=managed-service.timeweb.cloud` (`tls/timeweb-ca.crt`). The migrator role owns the schema; the application role `gorbusha_app` cannot bypass row-level security; the sweep role `gorbusha_sweeper` cannot log in, and the application role may switch to it inside a transaction but does not inherit it ([ADR 0053](../../docs/adr/0053-workspaces-access-rls-invitations-and-deletion.md), [runbook](../../docs/runbooks/staging.md#database-roles)). The application reaches PgBouncer over TLS with `sslmode=verify-full` against the internal CA. Migrations run on demand, so the migrator's password never lives in a long-running process. The owner's source file names: `HOME_EU_DATABASE_HOST`, `HOME_EU_DATABASE_PRIVATE_ADDRESS`, `HOME_EU_DATABASE_PORT`, `HOME_EU_DATABASE_NAME`, `HOME_EU_MIGRATOR_USER`, `HOME_EU_MIGRATOR_PASSWORD`, `HOME_EU_APP_USER`, `HOME_EU_APP_PASSWORD` and `HOME_EU_S3_*`.

**Visitor's country.** The edge removes `X-Country-Code` from every request: only the edge may name the country (ADR 0048), and it does not look the country up yet. The backend therefore sees no country: the interface language picks the sign-in buttons.

### Set up or refresh, as root

```bash
R=/root/gorbusha/deploy/staging
install -o deploy -g deploy -m 640 $R/compose.yaml /srv/gorbusha/compose.yaml
install -d -o deploy -g deploy /srv/gorbusha/deploy/pgbouncer
install -o deploy -g deploy $R/pgbouncer/* /srv/gorbusha/deploy/pgbouncer/
install -d -o deploy -g deploy /srv/gorbusha/deploy/valkey
install -o deploy -g deploy -m 644 $R/valkey/* /srv/gorbusha/deploy/valkey/
sh $R/valkey-host.sh /srv/gorbusha      # kernel memory settings and the nodes' own disks
install -m 755 $R/certificate.sh /srv/gorbusha/deploy/certificate.sh
install -m 755 $R/release.sh /srv/gorbusha/deploy/release.sh
install -m 755 $R/observability-start.sh /srv/gorbusha/deploy/observability-start.sh
install -m 755 $R/pgbouncer-start.sh /srv/gorbusha/deploy/pgbouncer-start.sh
install -m 644 $R/systemd/gorbusha-observability.service $R/systemd/gorbusha-pgbouncer.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable gorbusha-observability.service gorbusha-pgbouncer.service
python3 $R/render-env.py /root/gorbusha/.env /srv/gorbusha   # generated secrets are kept
sh $R/internal-tls.sh /srv/gorbusha
sh /srv/gorbusha/deploy/certificate.sh issue /srv/gorbusha   # once, before the edge listens on 80
cd /srv/gorbusha
docker compose --profile migrate run --rm migrate upgrade
docker compose up -d
```

The certificate renews through `gorbusha-certificate.timer` (twice a day, `certificate.sh renew`), which copies it to `tls/edge` and reloads the edge.

**After a reboot** `gorbusha-pgbouncer.service` runs [pgbouncer-start.sh](pgbouncer-start.sh) as soon as Docker is up: Docker's restart policy left PgBouncer stopped after the reboot of 2026-12-23, and the platform had no database for 11 minutes. The script recreates PgBouncer when it is not running and leaves a running one alone ([runbook](../../docs/runbooks/staging.md#after-a-reboot)).

Production notes (2026-12-11):

- **Source of settings.** The owner's production file is `/root/gorbusha/.env.production` (mode 600, never in git): the database and bucket (`HOME_EU_*`), keys generated for production only (Fernet, token signing, directory HMAC, LiveKit), the admin's login hash, the AI providers and Turnstile. Render with `python3 $R/render-env.py /root/gorbusha/.env.production /srv/gorbusha`.
- **Mail.** Without `SMTP_USER` the render writes `EMAIL_DELIVERY_ENABLED=false`: mail is written to the database and closed without SMTP, and the gate does not ask for mailboxes. Adding `SMTP_*` and rendering again turns it on.
- **Push.** `render-env.py` creates a VAPID key pair once in `secrets/generated.env` and writes it to `.env.staging`; keys in the owner’s `.env` (`NOTIFICATIONS_VAPID_*`) win. The backend gate refuses to start with push enabled and missing keys ([PWA and push](../pwa.md)).
- **Observability image.** Docker 29 cannot mount image volumes of a long `ghcr.io/…@sha256:…` name ("file name too long"); `release.sh` runs the stack from the same image under a short local tag `gobs:<id>`.
- **Host.** 72.56.118.225 (`NODE_IP` of LiveKit); a 4 GB swap file; the database at 192.168.0.6 over the private network.

## Calls

Meetings A15 ([plan](../../docs/plan/slices/meetings.md), ADR 0072 MR-D14): LiveKit runs in the plane, on this host only.

| Service | Image | Limits | Outside |
|---|---|---|---|
| `livekit` | `livekit/livekit-server:v1.13.11`, uid 65534, read-only root | 512 MB (swap included), 1 CPU, `GOMEMLIMIT` 460 MiB | TCP 7881 (ICE), UDP 7882 (ICE), UDP 3478 (TURN), UDP 30000–30099 (TURN relay), IPv4 only |
| `livekit-redis` | `redis:8.10.2-alpine`, no disk, ACL user | 64 MB, 0.25 CPU | — |
| `egress` | `livekit/egress:v1.15.0` on the plane's network, `SYS_ADMIN` for Chrome's sandbox | 1 GB, 1 CPU | — |

- **Names.** `rtc.gorbusha.tech` (signalling) and `turn.gorbusha.tech` (TURN/TLS) point at this host and share 443 with the cabinet: the edge splits them by SNI and terminates TLS for both with its one certificate. LiveKit advertises `turns:turn.gorbusha.tech:443?transport=tcp` and `turn:72.56.118.225:3478?transport=udp` to clients, and gathers ICE candidates only from the plane's IPv4 (`172.30.42.0/24`), mapped to `72.56.118.225` — without that filter it also advertised its IPv6 address on the plane, `fd42:…`, which no client outside can reach.
- **Files.** `render-env.py` writes, through `livekit_files.py`, `secrets/livekit.yaml` (uid 65534), `secrets/egress.yaml` (uid 1001) and `secrets/livekit-redis.acl` from `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET` in the owner's `.env` and a Redis password generated once; the backend's `LIVEKIT_*` — with `LIVEKIT_TURN_HOST`, the TURN name the messenger's one-to-one calls use (ADR 0112) — and `MEETINGS_*` (ceiling 4, one recording, 30 minutes); the edge's names; Prometheus's targets `livekit:6789` and `egress:9090`; the probes of `rtc` and `turn`.
- **Release.** `release.sh` never touches LiveKit: recreating it ends every call. Changes go through `docker compose up -d --force-recreate livekit egress` by hand, when no call runs ([runbook](../../docs/runbooks/staging.md#calls-livekit)).
- **Set up, as root,** after the DNS records: the refresh commands above, then `sh /srv/gorbusha/deploy/certificate.sh expand /srv/gorbusha` for the two names and `docker compose up -d` in `/srv/gorbusha`.

## Observability

F5 ([plan](../../docs/plan/packages/F5-observability.md), step 10): the stack of [deploy/observability](../observability/README.md) runs as its own Compose project `gorbusha-staging-observability` in `/srv/gorbusha/observability`, on the plane's network, so a restart or failure of the plane does not stop the monitoring that reports it.

| Path | What | From |
|---|---|---|
| `observability/compose.yaml`, `observability/compose.staging.yaml` | the stack; the staging file takes every config, rule and dashboard from the configuration image | `deploy/observability/` |
| `observability/.env` | `COMPOSE_FILE` and `GORBUSHA_OBSERVABILITY_IMAGE` | `render-env.py`, then the release |
| `secrets/alertmanager/` | the monitoring bot, chat and heartbeat address (uid 65534) | `render-env.py` from `MONITORING_TELEGRAM_*`, `HEARTBEAT_PING_URL` |
| `secrets/grafana/admin-password` | Grafana's admin password, generated once (uid 472) | `render-env.py` |
| `telemetry/probe-targets/probes.yml` | the health probe through the edge and TCP to the database over the private network | `render-env.py` |
| `telemetry/loki`, `telemetry/tempo` | 5 GB and 3 GB file systems (image files, systemd mount units): Loki and Tempo delete only by time, the file system caps their size | `telemetry-disks.sh` |

- The plane's services log with the Compose labels, so the collector ships their lines; the roles send traces to `collector:4318`, the edge its root spans to `collector:4317`, and business alerts go to `alertmanager:9093` (`ALERTING_ENABLED=true`).
- `grafana.gorbusha.tech` is a server of the edge with the same certificate (its second name, `certificate.sh expand`), proxied to `grafana:3000`, sign-in attempts limited to 10 a minute per address. The edge leaves the server out when `GORBUSHA_GRAFANA_SERVER_NAME` is empty, as locally.
- Set up, as root, after the plane: `sh $R/telemetry-disks.sh /srv/gorbusha`, then `install -d -o deploy -g deploy /srv/gorbusha/observability && install -o deploy -g deploy -m 640 /root/gorbusha/deploy/observability/compose.yaml /root/gorbusha/deploy/observability/compose.staging.yaml /srv/gorbusha/observability/`, `render-env.py` as above, `sh /srv/gorbusha/deploy/certificate.sh expand /srv/gorbusha`. The next release brings the configuration image and starts the stack.
- **After a reboot** `gorbusha-observability.service` runs [observability-start.sh](observability-start.sh) as soon as Docker is up: a container whose configuration is mounted from an image does not survive a restart of Docker, so the script recreates every service that is not running, one at a time, and leaves the running ones alone ([runbook](../../docs/runbooks/staging.md#observability)).

## Release from CI

[ADR 0050](../../docs/adr/0050-staging-release-from-ci.md). When CI passes on `main` (it is started by hand: `gh workflow run ci.yml --ref main`) and the commit is newer than the one staging runs (the latest successful deploy's), [release.yml](../../.github/workflows/release.yml) builds the three images, pushes them to GHCR as `ghcr.io/shakhbanovzurab-beep/gorbusha-<backend|edge|observability>:<commit>` and calls the host over SSH. The observability image holds files only — the stack's configs, rules and dashboards (F5-D6). Releases queue; none is cancelled midway.

The application's secrets never leave the host: `render-env.py` stays their only source. The GitHub environment `staging` holds only:

| Name | Kind | What |
|---|---|---|
| `STAGING_SSH_KEY` | secret | the deploy key's private part |
| `CABINET_ENV` | secret | the cabinet's build variables, the same lines as `secrets/cabinet.env` |
| `STAGING_SSH_HOST` | variable | `gorbusha.tech` |
| `STAGING_SSH_KNOWN_HOSTS` | variable | `gorbusha.tech ssh-ed25519 …`, the host's public key |

The key's line in `/home/deploy/.ssh/authorized_keys` is `restrict,command="/srv/gorbusha/deploy/release.sh" ssh-ed25519 …`: the key runs nothing but [release.sh](release.sh). The script accepts only `release <actor> <backend image> <edge image> [<observability image>]` — images of this repository's GHCR namespace with a commit tag and a digest, all from one commit — and reads the job's registry token from stdin; the token pulls the images from a temporary Docker config and expires with the job.

`release.sh` follows §17: the observability stack with the commit's configuration image — the release fails unless Prometheus and Loki load exactly the rules the image holds — then the database migrations, then the task consumers and the scheduler, the agent worker, `api`, `ws` and the edge, each waiting until healthy, then `/v1/health` through the edge. The agent worker (`workers-agent`, Leo's turns) is handed over like `api`: the new one takes turns before the old one gets SIGTERM, and the old one finishes the turns it holds within its 200 s grace (ADR 0068 AG-D12). `api` and `ws` are handed over with no downtime: a second container with the new image starts next to the old one, becomes healthy, the edge learns its address (it re-resolves every 10 s), and only then the old one gets SIGTERM; a request that did not reach it is retried on the new one. The edge is recreated in place when its image changes (every cabinet change): its fixed address and host ports allow one container, so connections are refused for about a second (0.7–0.9 s measured on 2026-10-16). A failed step puts the previous images back and fails the job; migrations stay (expand-only). In `/srv/gorbusha/releases`: `previous.env` (the images before the last release), `history.log` (one line per release: time, result, images). GHCR images other than the current and the previous release are removed from the host.

**A small change without CI.** Since 2026-12-11 CI runs after large batches of changes, not on every push. A small cabinet change is released by building the edge image on the host and swapping it in, as root: `docker build -f frontend/Dockerfile --secret id=cabinet_env,src=/srv/gorbusha/secrets/cabinet.env -t gorbusha-edge:<commit> .` from the checkout, a copy of `/srv/gorbusha/.env`, `GORBUSHA_EDGE_IMAGE='gorbusha-edge:<commit>'` in it, `docker compose --project-directory /srv/gorbusha up --detach --no-deps --pull never --wait edge`, then a line in `history.log`. The next CI release replaces it with the GHCR image; putting the saved `.env` back and running the same `up` rolls it back.

`sudo -u deploy /srv/gorbusha/deploy/release.sh rollback` returns to `previous.env` the same way, without migrations; the CI key cannot run it. What to do when something goes wrong: [the staging runbook](../../docs/runbooks/staging.md).

To redeploy a commit, re-run its Release workflow in GitHub. Changing an application secret: edit `/root/gorbusha/.env`, run `render-env.py`, then `docker compose up -d` in `/srv/gorbusha`. Changing the cabinet's build variables: update `CABINET_ENV` and release.

