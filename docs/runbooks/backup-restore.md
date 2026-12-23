# Runbook — backup, restore and disaster recovery

Gorbusha has one managed PostgreSQL primary and one private bucket
([ADR 0094](../adr/0094-one-database-one-bucket-no-homes.md)). The bucket holds price lists,
avatars, exports, recordings, support attachments and mail attachments.

**Targets:** RPO **15 minutes** (managed PITR), RTO **4 hours**. These are targets until the
owner records a rehearsal of the provider's own backup; a rehearsal that misses them changes
the target or the architecture, not the runbook. The logical path below was measured on
2026-12-23 on a local copy of 733 MB (520 000 sales, 40 000 orders): dump 11 s, restore 21 s.

## What must be protected

| Store | Contents | Protection |
|---|---|---|
| PostgreSQL | all account rows, orders, sales, support, analytics, files metadata | provider daily backup + PITR; restore rehearsal quarterly |
| S3 | objects the database points to | bucket versioning, lifecycle to cold storage, replication if the provider offers it |
| Valkey | tasks, locks, presence, meeting state | AOF every second on two nodes with their own disks; **derived**, never restored as truth |
| Cache | read cache | none by design |
| Secrets | `/root/gorbusha/.env`, `secrets/` on the host | host backup + owner password manager; never in git |

## Rehearsal (quarterly, on a copy)

Never restore over the live database for a rehearsal. Ask the provider for a new database from
a backup/PITR point, or restore a logical dump into a throwaway database.

**The dump keeps owners and privileges.** A restore with `--no-owner --no-privileges` looks
complete, with every row, index and policy, and does not work: measured on 2026-12-23, the
application's role could read 0 of its 214 tables, and the 23 functions that run with their
owner's rights belonged to the administrator who restored them, past row-level security.

The script dumps, restores, and compares the revision, the application's privileges, the
row-level security, the policies, the indexes and the functions' owners with the source. It
fails when any of them differs:

```bash
# The roles exist on the target's server first: gorbusha_migrator, gorbusha_app,
# gorbusha_sweeper (deploy/production/README.md). Never run it on the production host.
createdb -h 127.0.0.1 -U postgres gorbusha_restore
SOURCE_DATABASE_URL=... TARGET_DATABASE_URL=... scripts/ops/restore_rehearsal.sh --yes
```

After a restore by the provider run the same comparison by hand: `gorbusha migrate current`
names the released revision, and the application's role reads its tables:

```sql
SELECT count(*) FROM pg_class
WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'p')
  AND has_table_privilege('gorbusha_app', oid, 'SELECT');
SELECT DISTINCT pg_get_userbyid(proowner) FROM pg_proc
WHERE prosecdef AND pronamespace = 'public'::regnamespace;  -- gorbusha_migrator only
```

Rows to compare (run against the rehearsal database):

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
   owner the target restore point.
2. Stop writers: the API and WS roles, then the workers and the scheduler.
3. Restore in the provider's console to the chosen point; do not create a new cluster unless
   the primary is gone.
4. Run `gorbusha migrate current`; if the code is newer than the restored schema, run
   `gorbusha migrate upgrade` — never downgrade a restored database in a rush. Check the
   application's privileges and the functions' owners with the two queries above.
5. Start one API process, run `scripts/smoke/cutover.sh` against it, then start the other
   roles in the release order.
6. Rebuild derived data if the restore is older than the source: analytics rebuild for the
   affected days, outbox replay is automatic. Support/calendar/order source rows are truth.
7. Record the incident, the data loss window (if any), and the owner's decision to resume.

## Object storage

- Versioning is on for the bucket; a deleted object is restored from its version, not from
  the database.
- A database restore older than the bucket keeps pointing to objects that still exist; never
  delete the bucket as part of a database restore.
- A lost bucket is recovered from the provider's versioning/replica. Files whose
  metadata survived but bytes did not are reported by the file manager as unreadable and
  listed for the owner, not silently dropped.

## What is not restored

Valkey task streams and locks, the cache, LiveKit rooms and egress state. They are derived
or transient; the scheduler recreates its runs, the outbox relay resumes, and calls that were
live are over. Record the lost window in the incident.
