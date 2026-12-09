# Single-home EU cutover

This is the maintenance runbook for [ADR 0086](../adr/0086-one-eu-data-home.md). It moves
the last RU data into the EU cluster and bucket and then removes the RU services. Do not run
it as a rolling deploy: freeze writes for the whole copy.

## Before the window

- Announce the maintenance window.
- Take a fresh logical backup of both clusters and verify it restores into a scratch database.
- Take a bucket inventory (key, size, checksum where available) for `shosai-ru` and
  `shosai-eu`.
- Confirm that `directory_entries` is healthy: no duplicate address HMACs and no active row
  pointing at a missing user.
- Record the current application revision and the images on the host.

## Copy order

1. Stop API, WS, workers and scheduler. Leave PostgreSQL, PgBouncer, S3 and Valkey up.
2. Drain or pause the task streams; keep the task streams' state until the EU app has passed
   smoke tests.
3. Copy the RU business tables into EU. Exclude `alembic_version`, `home_identity`,
   `partition_policies`, `analytics_projection_state` and every EU platform table. The EU
   platform tables are already populated; the common business tables are empty before the
   copy.
4. Compare row counts per copied table and run foreign-key and RLS checks.
5. Copy every object from `shosai-ru` to `shosai-eu` under the same key. Compare size and
   checksum; do not delete the source bucket until the app has passed smoke tests.
6. Update the EU directory: `directory_entries.home = 'eu'` for every live entry. Do not copy
   the RU directory (it does not exist in the RU cluster).
7. Invalidate refresh sessions and access tokens. After the cutover, every migrated user
   signs in again. This also removes any task payload or UI state carrying an old home.
8. Set in `/srv/gorbusha/app.env`:

   ```dotenv
   GORBUSHA_ACTIVE_HOMES=eu
   ```

   Keep only `HOME_EU_DATABASE_URL`, `HOME_EU_MIGRATION_DATABASE_URL` and the EU S3
   variables. The RU variables may stay in the file during the first boot but are not read.
9. Deploy the backend and edge images, run `migrate upgrade`, and start the processes with the
   EU-only environment.

## Smoke tests

- `GET /v1/health` returns 200.
- Sign in as a migrated RU store and a migrated RU supplier.
- Open My Products, download a file, create and read a draft/order, and load Leo.
- Confirm `GET /v1/files/storage` reports the 50 GiB default and a real file.
- Confirm analytics counts before/after the copy for one business day.
- Confirm the old RU database receives no new writes and every process opens only EU.

## After the window

- Stop and remove the RU PostgreSQL, PgBouncer and RU bucket configuration.
- Keep the RU backups for the agreed retention period.
- Remove the RU env variables from the service environment.
- Re-run the backup/restore rehearsal for the single EU cluster.

## Rollback

Before the RU source is deleted, rollback is: stop the EU application, restore the RU env,
start the RU services, and restore the RU bucket. After the source is deleted, rollback is a
restore from the pre-cutover backup and a forward copy again; this is why the backups are kept.
