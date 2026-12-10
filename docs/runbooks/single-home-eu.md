# Single-home EU cutover

This is the maintenance runbook for [ADR 0090](../adr/0090-one-eu-data-home.md). It moves
the last RU data into the EU cluster and bucket and then removes the RU services. Do not run
it as a rolling deploy: freeze writes for the whole copy.

## Before the window

- Announce the maintenance window.
- Take a fresh logical backup of both clusters and verify it restores into a scratch database.
- Take a bucket inventory (key, size, checksum where available) for `gorbusha-ru` and
  `gorbusha-eu`.
- Confirm that `directory_entries` is healthy: no duplicate address HMACs and no active row
  pointing at a missing user.
- Record the current application revision and the images on the host.

## Copy order

1. Stop API, WS, workers and scheduler. Leave PostgreSQL, PgBouncer, S3 and Valkey up.
2. Drain or pause the task streams; keep the task streams' state until the EU app has passed
   smoke tests.
3. Copy the RU business tables into EU. Exclude `alembic_version`, `home_identity`,
   `partition_policies`, `analytics_projection_state`, `schedule_runs`, `outbox_messages`,
   `processed_events` and `refresh_sessions`; every EU platform table is already populated.
   The common business tables are empty before the copy.

   ```sh
   docker exec gorbusha-infra-postgres-ru-1 pg_dump -U gorbusha_migrator -d gorbusha \
     --data-only --schema=public \
     --exclude-table-data=public.alembic_version \
     --exclude-table-data=public.home_identity \
     --exclude-table-data=public.partition_policies \
     --exclude-table-data=public.analytics_projection_state \
     --exclude-table-data=public.schedule_runs \
     --exclude-table-data=public.outbox_messages \
     --exclude-table-data=public.processed_events \
     --exclude-table-data=public.refresh_sessions \
     --no-owner --no-privileges > /secure/ru-data.sql

   # The migration role is not a superuser: run the trigger-bypassing load as postgres.
   { echo "SET session_replication_role = replica;"; cat /secure/ru-data.sql; \
     echo "RESET session_replication_role;"; } |
     docker exec -i gorbusha-infra-postgres-eu-1 psql -U postgres -d gorbusha -v ON_ERROR_STOP=1
   ```

4. Compare row counts per copied table and run foreign-key and RLS checks. For every
   copied table the EU count equals the RU count; `effect_keys` and `provider_costs` add the
   rows the EU already had. A generated `LEFT JOIN` check over `pg_constraint` must report
   zero orphan rows for every foreign key.
5. Copy every object from `gorbusha-ru` to `gorbusha-eu` under the same key. Compare size and
   checksum; do not delete the source bucket until the app has passed smoke tests.

   ```sh
   cd backend && S3_ENDPOINT_URL=http://127.0.0.1:18333 \
     uv run python ../scripts/ops/copy_bucket.py \
     --source gorbusha-ru --target gorbusha-eu --execute
   ```

   Re-running the command is safe: an object whose size and ETag already match is skipped.
6. Update the EU directory: `directory_entries.home = 'eu'` for every live entry. Do not copy
   the RU directory (it does not exist in the RU cluster).
7. Invalidate refresh sessions and access tokens. After the cutover, every migrated user
   signs in again. This also removes any task payload or UI state carrying an old home.
   Delete the EU refresh sessions and replace the signing ring with a new single key
   (`IDENTITY_TOKEN_KEYS=k2:<new secret>`); old access tokens then fail verification.
8. Set in `/srv/gorbusha/app.env`:

   ```dotenv
   GORBUSHA_ACTIVE_HOMES=eu
   ```

   Keep only `HOME_EU_DATABASE_URL`, `HOME_EU_MIGRATION_DATABASE_URL` and the EU S3
   variables. The RU variables may stay in the file during the first boot but are not read.
9. Deploy the backend and edge images, run `migrate upgrade`, and start the processes with the
   EU-only environment.

## Cutover log — 2026-12-09

- Revision before and after: `x8a9b0c1d2e3` in both clusters.
- Backups: `ru-final.dump` and `eu-final.dump` in
  `/srv/gorbusha/backups/20261209-single-home/`; the RU dump restored into a scratch database
  with matching counts.
- Copied: 7 users, 7 organizations, 7 memberships, 5 orders, 2,889 catalog products, 5 storage
  files, 578 effect keys and 564 provider-cost rows; all 125 foreign keys had zero orphans.
- Bucket: 25 objects (20,477,674 bytes) copied to `gorbusha-eu`, verified by SHA-256; the
  `storage_files` pointers resolve to objects of the recorded size.
- Directory: 7 live entries changed from `home='ru'` to `home='eu'`; refresh sessions deleted.
- Deployed image `gorbusha-backend:production` (`sha256:a51cab62…`), `GORBUSHA_ACTIVE_HOMES=eu`;
  `/v1/health` 200, readiness listed only `homes.eu` and `storage.eu`, a migrated user's
  account, orders, files, catalogue and both dashboards returned 200, a real file
  downloaded from the EU bucket, and a token signed with the old key returned 401.
- Analytics rebuild for 30 days reconciled one drifted day; all scheduled tasks since the
  restart ran with `home=eu`.
- The RU PostgreSQL and PgBouncer are stopped; the source bucket keeps its 25 objects for the
  retention period and the services start only with the `ru-tests` profile.

## Smoke tests

- `GET /v1/health` returns 200.
- Sign in as a migrated RU store and a migrated RU supplier.
- Open My Products, download a file, create and read a draft/order, and load Leo.
- Confirm `GET /v1/files/storage` reports the 50 GiB default and a real file.
- Confirm analytics counts before/after the copy for one business day.
- Confirm the old RU database receives no new writes and every process opens only EU.

## After the window

- Stop and remove the RU PostgreSQL, PgBouncer and RU bucket configuration. On the shared
  host the services stay defined for the two-home test harness but carry the `ru-tests`
  Compose profile, so a normal `up` does not start them.
- Keep the RU backups and the source bucket for the agreed retention period.
- Remove the RU env variables from the service environment.
- Re-run the backup/restore rehearsal for the single EU cluster. On 2026-12-09
  `eu-post-cutover.dump` restored into a scratch database with the same 7 users, 5 orders,
  2,889 products and 599 provider-cost rows.

## Rollback

Before the RU source is deleted, rollback is: stop the EU application, restore the RU env,
start the RU services, and restore the RU bucket. After the source is deleted, rollback is a
restore from the pre-cutover backup and a forward copy again; this is why the backups are kept.
