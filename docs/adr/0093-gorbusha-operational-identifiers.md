# ADR 0093 — Operational identifiers move to the gorbusha spelling

- **Status:** accepted by the owner on 2026-12-10. Completes [GB-D1](../gorbusha/06-DECISIONS.md#gb-d1--package-and-product-identity); supersedes the identifier table of [ADR 0037](0037-rebrand-whisperer-to-shosai.md) and the domain of [ADR 0040](0040-shosai-tech-is-the-domain.md).
- **Context:** GB-D1 renamed the code and product to Gorbusha but kept the operational identifiers on the `shosai` spelling until a cutover. The owner decided to rename them in the same step instead.

## Decision

Every identifier that still carried the earlier product name now uses `gorbusha`:

| Was | Now |
|---|---|
| Domain `shosai.tech` and its subdomains (`rtc.`, `turn.`, `grafana.`, `api.`) | `gorbusha.tech` and the same subdomains |
| PostgreSQL database `shosai`, roles `shosai_app`, `shosai_migrator`, `shosai_sweeper`, test databases `shosai_test_<N>` | `gorbusha`, `gorbusha_app`, `gorbusha_migrator`, `gorbusha_sweeper`, `gorbusha_test_<N>` |
| Buckets `shosai-ru`, `shosai-eu` | `gorbusha-ru`, `gorbusha-eu` |
| Cookies `shosai_admin`, `shosai_connect`, `shosai_consent` | `gorbusha_admin`, `gorbusha_connect`, `gorbusha_consent` |
| Valkey keys `shosai:<purpose>:…` | `gorbusha:<purpose>:…` |
| Metrics `shosai_*`, OTel `service.name` `shosai` | `gorbusha_*`, `gorbusha` |
| Desktop sign-in scheme `shosai://auth` | `gorbusha://auth` |
| Images `shosai-backend`, `shosai-edge`, `shosai-observability`; Compose projects `shosai-*` | `gorbusha-*` |
| Variables `SHOSAI_*` of the edge, init script and deploy | `GORBUSHA_*` |
| Server paths `/srv/shosai`, systemd units `shosai-*`, NGINX includes `/etc/nginx/shosai` | `/srv/gorbusha`, `gorbusha-*`, `/etc/nginx/gorbusha` |
| Contracts package `shosai-contracts` / `shosai_contracts` | `gorbusha-contracts` / `gorbusha_contracts` |

Historical records keep the old name where it names the earlier product: ADR 0037, ADR 0040, the reconciliation [02-SHOSAI_RECONCILIATION.md](../gorbusha/02-SHOSAI_RECONCILIATION.md), the G0 plan and GB-D1, and the 書斎 origin of the mark in [docs/brand](../brand/README.md).

## Consequences

- Local environments start clean: the Compose project `gorbusha-local` has its own volumes and the init script creates the new databases and roles.
- An environment already running on the old identifiers needs a cutover before its next deploy: DNS and TLS for `gorbusha.tech`, `ALTER ROLE … RENAME` and `ALTER DATABASE … RENAME` (or a fresh home), new buckets with the objects copied, `/srv/gorbusha` and the renamed systemd units, and the new variables in its `.env`. Valkey keys and sessions are not carried over: users sign in again.
- Metric history under `shosai_*` is not renamed; dashboards and alerts read `gorbusha_*` from the cutover on.
- Desktop builds must open `gorbusha://auth`; a build registered only for `shosai://` cannot finish a browser sign-in.
