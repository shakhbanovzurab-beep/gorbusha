# G10 — Production hardening and cutover

**Goal:** the marketplace is ready to run in production and the first end-to-end
transaction is signed off.

**Depends on:** G0-G9. This package is operational: most of its steps need the production
host, provider credentials and a seeded data set, which this workspace does not hold. The
code, checks, runbooks and rehearsals that can live in the repository are delivered here;
the measured results are recorded only after they run on the real host.

## Status

| Step | Delivered in the repository | Still needs the real environment |
|---|---|---|
| 1. Load and capacity | `scripts/load/cabinet_load.py` (concurrency, duration, p50/p95/p99, exit on the promised p95); the 2.5M/1M/10M seed shape and targets in the architecture §11 | Seeded copy, run and `EXPLAIN` capture; measured numbers |
| 2. Security review | `scripts/ci/check_secrets.py`, existing isolation/SSRF/key/webhook/SQL tests, Semgrep and `pip-audit` in CI; checklist in [security-review.md](../runbooks/security-review.md) | External penetration checklist, provider legal review |
| 3. Observability | F5 stack: Prometheus rules, Grafana dashboards, Loki, Tempo, Alertmanager, SLOs and the alert runbook | On-call rotation and escalation contacts |
| 4. Backup/restore/DR | [backup-restore.md](../runbooks/backup-restore.md): PITR per home, S3 versioning, restore rehearsal, RPO/RTO | A rehearsal against a copy of each home, recorded RPO/RTO |
| 5. Deployment | `deploy/staging/` (Compose, NGINX, TLS, LiveKit, PgBouncer), `release.sh`, `rollback`, CI → GHCR → host | Production host, domains, certificates, LiveKit/TURN addresses, provider secrets |
| 6. Runbooks | [operations.md](../runbooks/operations.md) (onboarding/moderation, imports, webhooks, payments, key compromise, deletion, incidents) and the existing [staging.md](../runbooks/staging.md), [alerts.md](../runbooks/alerts.md) | Names, phone numbers and escalation paths of the owner's team |
| 7. Cutover | [cutover.md](../runbooks/cutover.md) with the go/no-go and rollback path; `scripts/smoke/cutover.sh` | Backup, import, staging smoke, go/no-go meeting, production smoke |
| 8. Post-launch | First-week metric list in [cutover.md](../runbooks/cutover.md) | The actual week and owner review |

## Capacity targets

From architecture §11, to be validated, not measured facts:

| Quantity | Target |
|---|---|
| DAU | 10 000 |
| Suppliers / stores | 500 / 3 000 |
| Market listings | 2.5 M after best-offer collapse |
| Orders | 2 000/day, peak 10/s |
| Sales | 50 000/day, peak 20/s |
| Messages | 100 000/day, peak 50/s |
| Open API | 2 M requests/day, peak 200/s |
| Webhooks | 300 000 deliveries/day, peak 80/s |
| Concurrent meetings | 50 |
| Database | catalogue + orders + sales < 1 TB/year/home |
| Latency | p95 300 ms cabinet, 500 ms market |

The load probe:

```bash
uv run --with httpx python scripts/load/cabinet_load.py \
  --base-url https://staging.example --path /v1/catalog/market \
  --token "$CABINET_TOKEN" --role store --concurrency 50 --seconds 60 --p95-ms 500
```

Run it for the market, order create/read, messaging REST, dashboards and the open API; save
the output with the seed shape and the `EXPLAIN (ANALYZE, BUFFERS)` plans of the five
queries the architecture names. A target without that record stays a target.

## Gates

The repository gates already required by G0-G9 remain: Python Doctor 100, mypy strict,
Ruff, import-linter, frontend typecheck/tests/build/React Doctor 100, Semgrep, dependency
audit, secret scan, Compose configuration, shellcheck of the deploy scripts and the
observability configuration check.

## Cutover sign-off

The package is not signed off until the owner records in the cutover runbook: the restored
backup dates, the load numbers, the security review result, the staging smoke, the go/no-go
names and the first production transaction's ids. Until then this document is the
implementation record, not a production certificate.

## Local rehearsal, 2026-11-23

These runs exercise the scripts, not the promised capacity: the local host has a developer
data set, no seeded 2.5 M listings, no PITR archive and no external attacker.

- **Load probe (HTTP path).** `cabinet_load.py` against the local API, `/v1/health`,
  concurrency 10, 10 s: **7 980 requests, 0 failures, 200 only; p50 6.1 ms, p95 36.8 ms,
  p99 122.2 ms, mean 12.5 ms** (ceiling 300 ms). This measures the edge and framework path;
  the market/order/dashboard queries still need the seeded copy and `EXPLAIN (ANALYZE,
  BUFFERS)`.
- **Secret scan.** `scripts/ci/check_secrets.py`: no high-signal secrets in tracked files.
- **Cutover smoke.** `scripts/smoke/cutover.sh` against `http://127.0.0.1:8000` with
  `CUTOVER_EXPECT_DOCS_CLOSED=0`: `health` 200. The account, catalogue, orders, support and
  calendar checks need `CUTOVER_TOKEN`; the script refuses nothing when it is absent, so this
  run proves only the public edge.
- **Restore rehearsal.** Not run: it needs a second database and a PITR archive. The script
  refuses to run against its source; the real rehearsal records RPO/RTO per home.

**Still not signed off.** The production host, domain/TLS, LiveKit/TURN, acquirer and
Telegram credentials, a seeded staging copy, a PITR rehearsal and an external penetration
test are absent. The go/no-go and the first production transaction stay open until the owner
records them in [cutover.md](../runbooks/cutover.md).

## Audit load rehearsal, 2026-12-16

A local single-process API through the local PgBouncer on a shared 6-vCPU host, with a
synthetic seed of **100 000 market listings** (25 000 matching product keys across 4
suppliers), 200 orders and no 2.5 M production copy. Another session's tests ran during the
runs, so the absolute numbers are a floor, not a capacity certificate.

- **Indexes (`32828de7a6a3`).** Warm `market_catalog ORDER BY name, listing_id LIMIT 21`
  went from **387 ms to 2.7 ms**; the `EXPLAIN (ANALYZE, BUFFERS)` page plan from **315 ms
  to 1.1 ms** after the name index. Price keyset sort went to 3.9 ms.
- **Market page, concurrency 10, 15 s (5 s totals/facets cache):** 1 197 requests,
  0 failures; p50 104.6 ms, **p95 141.9 ms**, p99 1 039.9 ms (ceiling 500 ms). Before the
  cache the same probe gave p50 933.6 ms, p95 1 309.7 ms (concurrency 10), and the three
  count queries alone took ~300 ms per request.
- **Market price-desc / search / facets, concurrency 10, 10 s:** p95 145.4 / 130.9 /
  72.6 ms, 0 failures each.
- **Health, concurrency 10, 10 s:** 6 134 requests, 0 failures; p50 9.4 ms, p95 13.2 ms,
  p99 49.3 ms.
- **Orders list, concurrency 10, 10 s, 200 orders (208 KB response):** 249 requests,
  0 failures; p50 396.6 ms, **p95 522.4 ms**, p99 570.1 ms. The 300 ms cabinet ceiling is
  not met: the endpoint returns the whole order history with lines and events and has no
  pagination; follow-up is keyset pagination of the list and its response projection.
  Before the nested-transaction fix, the same probe saw 6 of 157 answers as 503
  (`pool_timeout` 2 s) because avatar signing opened a second pooled connection while the
  order transaction held one; after passing the session, 0 failures.
- **Store dashboard, one request:** 85 ms; its units-bought query now aggregates in SQL.
