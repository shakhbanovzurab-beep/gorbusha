# ADR 0090 — One physical data home in the EU

- **Status:** accepted by the owner on 2026-12-09. Completed by [ADR 0094](0094-one-database-one-bucket-no-homes.md), which removes the two-home code.
- **Supersedes:** the two-home parts of [ADR 0004](0004-migrated-accounts-start-in-russian-home.md),
  [ADR 0005](0005-data-without-owner-in-eu-home.md) and [ADR 0044](0044-a-bucket-per-data-home.md).
  The directory still lives in the EU; the rest of those documents remain historical.
- **Context documents:** [03-ARCHITECTURE.md](../gorbusha/03-ARCHITECTURE.md),
  [backup-restore](../runbooks/backup-restore.md), [F1 plan](../plan/packages/F1-backend-foundation.md).

## Context

The platform currently has two logical data homes: RU (PostgreSQL and bucket `gorbusha-ru`) and
EU (PostgreSQL and bucket `gorbusha-eu`). The owner has decided that Gorbusha will operate one
physical copy of its data: one PostgreSQL cluster behind PgBouncer and one S3 bucket, both in
the EU. There is no RU data-residency requirement for the product, and one store removes a
second failure domain, a second backup path and two cross-border copies from the operating
model.

## Decision

1. **One PostgreSQL cluster in the EU**, with PgBouncer in front, is the source of truth for
   every account, person, file pointer, order and projection. The RU cluster is retired after
   its data is copied and verified.
2. **One S3 bucket**, `gorbusha-eu`, holds every object. The RU bucket is copied into it and
   retired. Object keys keep their current values; the bucket is not part of the key.
3. **One logical home at runtime.** Production sets `GORBUSHA_ACTIVE_HOMES=eu`. The `Home`
   enum keeps the historical `ru` member so old tokens, task payloads and migrations remain
   readable, but runtime loops use `active_homes()` and never open a database or bucket that
   is not configured. A legacy `ru` token is interpreted as the effective EU home.
4. **New accounts go to the EU.** Country/language routing (`home_for_country`,
   `home_for_visitor`) returns the only enabled home.
5. **Valkey stays shared**, as it is today: it is not a data home. It remains in the EU and
   has no per-home residency copy.
6. **The cutover is a maintenance operation**, not a rolling live migration: backup, copy,
   verify, update directory rows, drain queues, invalidate sessions, deploy the EU-only
   configuration, then remove the RU Compose services. The runbook is
   single-home-eu, removed by [ADR 0094](0094-one-database-one-bucket-no-homes.md): no
   environment held data in a Russian home, so no cutover was run.

## Consequences

- The Russian database and bucket are no longer part of the production topology. A RU user
  now reaches the EU cluster; this increases latency for those users and is accepted.
- One PostgreSQL failure domain: backups, PITR, replication and restore rehearsals cover one
  cluster. The RPO/RTO of the EU cluster becomes the platform's RPO/RTO.
- Reports, admin aggregates and background loops must not count the same rows twice. Runtime
  code and job declarations use `active_homes()`; `EVERY_HOME` remains in historical
  migrations only.
- The directory and platform tables stay in the EU, so directory lookups do not cross a home.
- A future legal or latency requirement to restore RU residency needs a new ADR and a data
  transfer back; this decision is intentionally one-way.

## Cutover evidence

The cutover is complete only when all of the following hold:

- RU row counts equal the copied EU row counts for every business table, with the platform
  tables excluded and compared separately;
- every RU object key is present in the EU bucket with the same size and checksum;
- `directory_entries.home` is `eu` for every live account;
- the application starts with only `HOME_EU_*` and `GORBUSHA_ACTIVE_HOMES=eu`;
- sign-in, file download, order creation and Leo turn succeed for a migrated RU account;
- the old RU services are stopped and no scheduled job opens them.

## Rejected alternatives

- **Keep two physical homes for latency.** Rejected: there is no requirement for RU residency,
  and two stores double the operational surface.
- **Keep two buckets on one cluster.** Rejected: one bucket is enough, and object keys already
  identify their owner.
- **Point both logical home aliases at the same EU cluster indefinitely.** Rejected: every
  cross-home loop would double-count rows and the topology would lie about the failure domain.
