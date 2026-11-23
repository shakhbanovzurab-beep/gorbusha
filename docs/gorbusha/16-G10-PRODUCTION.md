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
