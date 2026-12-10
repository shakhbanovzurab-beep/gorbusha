# Runbook — backup, restore and disaster recovery

Each home is a managed PostgreSQL primary. The two homes are independent: a restore of one
never touches the other. Buckets are per home and hold price lists, avatars, exports,
recordings, support attachments and mail attachments.

**Targets:** RPO **15 minutes** (managed PITR), RTO **4 hours** per home. These are targets
until the owner records a rehearsal; a rehearsal that misses them changes the target or the
architecture, not the runbook.

## What must be protected

| Store | Contents | Protection |
|---|---|---|
| PostgreSQL RU/EU | all account rows, orders, sales, support, analytics, files metadata | provider daily backup + PITR; restore rehearsal quarterly |
| S3 RU/EU | objects the database points to | bucket versioning, lifecycle to cold storage, replication if the provider offers it |
| Valkey | tasks, locks, presence, meeting state | AOF every second; **derived**, never restored as truth |
| Cache | read cache | none by design |
| Secrets | `/root/gorbusha/.env`, `secrets/` on the host | host backup + owner password manager; never in git |

## Rehearsal (quarterly, on a copy)

Never restore over a live home for a rehearsal. Ask the provider for a new database from a
backup/PITR point, or restore a logical dump into a throwaway database.

```bash
# 1. A logical copy at a known point (the provider's console does PITR; this is the check).
pg_dump --format=custom --no-owner --no-privileges "$HOME_RU_DATABASE_URL" > /secure/ru.dump

# 2. Restore into a throwaway database on a machine that is not production.
createdb -h 127.0.0.1 -U postgres gorbusha_restore
pg_restore --no-owner --no-privileges --dbname=postgresql://127.0.0.1/gorbusha_restore /secure/ru.dump

# 3. The schema must be the released revision, not older.
cd backend
uv run --env-file ../.env gorbusha migrate current   # against the rehearsal addresses only
```

Validation queries (run against the rehearsal database):

```sql
SELECT count(*) FROM organizations;
SELECT count(*) FROM memberships;
SELECT count(*) FROM orders;
SELECT count(*) FROM order_items;
SELECT count(*) FROM sales;
SELECT count(*) FROM analytics_account_daily;
SELECT max(created_at) FROM orders;
SELECT max(occurred_at) FROM sales;
```

Compare the counts and the newest timestamps with the source at the backup point. Then start
a **read-only** API process against the rehearsal database and run the smoke script with a
read token: sign-in, catalogue, orders, support, calendar, dashboard. A restore is accepted
only when the row counts match and the smoke passes.

Record in the cutover log: backup point, restore start/end, row counts, smoke result,
measured RPO and RTO.

## Restoring production

1. Declare an incident (see [operations.md](operations.md#incident-response)) and tell the
   owner the affected home and the target restore point.
2. Stop writers for the home: stop the API and WS roles for it, then the workers and the
   scheduler. Reads that need the other home keep working.
3. Restore in the provider's console to the chosen point; do not create a new cluster unless
   the primary is gone.
4. Run `gorbusha migrate current`; if the code is newer than the restored schema, run
   `gorbusha migrate upgrade` — never downgrade a restored database in a rush.
5. Start one API process, run `scripts/smoke/cutover.sh` against it, then start the other
   roles in the release order.
6. Rebuild derived data if the restore is older than the source: analytics rebuild for the
   affected days, outbox replay is automatic. Support/calendar/order source rows are truth.
7. Record the incident, the data loss window (if any), and the owner's decision to resume.

## Object storage

- Versioning is on for both buckets; a deleted object is restored from its version, not from
  the database.
- A database restore older than the bucket keeps pointing to objects that still exist; never
  delete the bucket as part of a database restore.
- A bucket lost in one home is recovered from the provider's versioning/replica. Files whose
  metadata survived but bytes did not are reported by the file manager as unreadable and
  listed for the owner, not silently dropped.

## What is not restored

Valkey task streams and locks, the cache, LiveKit rooms and egress state. They are derived
or transient; the scheduler recreates its runs, the outbox relay resumes, and calls that were
live are over. Record the lost window in the incident.
