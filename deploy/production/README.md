# Production deployment

Production uses the same images, Compose topology, edge and release procedure as staging;
the differences are the host, the managed services, the domains and the secrets. The
authoritative procedure is [deploy/staging/README.md](../staging/README.md) — follow it with
the production values below, not a second manifest that can drift.

## Differences from staging

| Item | Staging | Production |
|---|---|---|
| Host | development machine | owned production host, two edge nodes when the load requires |
| PostgreSQL | Timeweb managed, one database over the private network (ADR 0094) | the same database, PITR on, restore rehearsal recorded |
| Bucket | one private bucket (Timeweb `ru-1` until moved to the EU) | the production bucket, versioning on, lifecycle to cold storage |
| Valkey / cache | local Compose | managed replica; AOF and `noeviction` as in staging |
| Domains | `gorbusha.tech` / `rtc` / `turn` | the owner's production domains |
| Secrets | `/root/gorbusha/.env` | owner's password manager + `/root/gorbusha/.env`; never in git or CI |
| Release | every green `main` commit | the same workflow, with the `production` GitHub environment and its host/key |
| Monitoring | Telegram owner chat | on-call rotation and escalation from [operations.md](../../docs/runbooks/operations.md#incident-response) |

## Release

1. CI green on the release commit; staging has run it for at least one hour.
2. Backup/PITR marker taken; the go/no-go is recorded
   ([cutover.md](../../docs/runbooks/cutover.md)).
3. Run the release workflow for the production environment (same `release.sh` contract:
   images from one commit, migrations, roles in order, edge, `/v1/health` through the edge).
4. `scripts/smoke/cutover.sh` against the production edge with a real token.
5. Watch readiness, p95, queue age and outbox lag for one hour.

## Rollback

`release.sh rollback` returns the previous images without migrations. A production rollback
is an incident decision; record it in the incident and the cutover log. If the previous
images cannot start, use [staging.md](../../docs/runbooks/staging.md) and
[backup-restore.md](../../docs/runbooks/backup-restore.md).

## Security and retention

- TLS: the edge's certificate renews by timer; HSTS, CSP and the download sandbox stay on.
- Backups: provider PITR + daily backup; S3 versioning; quarterly rehearsal.
- Logs: no personal data; retention as in the observability stack.
- Secrets: rotate on the schedule the owner sets and immediately after a compromise.
