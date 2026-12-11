# ADR 0094 — One database, one bucket, no data homes

- **Status:** accepted by the owner on 2026-12-10. Completes [ADR 0090](0090-one-eu-data-home.md)
  and supersedes the two-home parts of [ADR 0004](0004-migrated-accounts-start-in-russian-home.md),
  [ADR 0005](0005-data-without-owner-in-eu-home.md), [ADR 0010](0010-home-scoped-revisions-in-one-alembic-history.md)
  and [ADR 0044](0044-a-bucket-per-data-home.md).
- **Context documents:** [ARCHITECTURE.md](../design/ARCHITECTURE.md) §4, §6;
  [ADR 0042](0042-valkey-without-tls-inside-the-private-network.md).

## Context

ADR 0090 moved production to one physical home in the EU but kept the two-home model in the
code: the `ru` home value, per-home settings, the country-to-home routing, the cross-home
copy saga and a two-home test harness, all switched off at runtime by
`GORBUSHA_ACTIVE_HOMES=eu`. The owner decided that the platform stays in the EU only and that
everything built for the Russian home is removed, not merely disabled.

## Decision

1. **One PostgreSQL database in the EU** is the source of truth. It runs on its own machine and
   the plane reaches it over the private network (`192.168.0.6:5432`), through PgBouncer on the
   plane. The migration role owns the schema; the application role has no `BYPASSRLS`; the sweep
   role cannot log in and is switched to inside workers' and the scheduler's transactions
   (ADR 0053 point 2), as before.
2. **One private S3 bucket.** It is in Timeweb's `ru-1` region for now; the owner moves it to an
   EU provider before launch, which changes only its settings.
3. **Valkey everywhere a Redis-protocol store is used.** The managed Valkey keeps task streams,
   locks, rate limits and run state with `noeviction`. The LRU cache stays a separate container,
   now on the Valkey image: one store cannot both evict under memory pressure and keep task
   streams.
4. **No data homes in the code.** Stage A removes the Russian home: its value, settings, Compose
   services, bucket, test databases, country routing and cross-home copy. Stage B removes the
   home concept itself: one set of database and bucket settings, one session factory, no home in
   tokens, task payloads, scopes or the directory.
5. **Historical data needs no migration:** no environment holds production data in a Russian
   home (ADR 0090's cutover was never needed in production).

## Consequences

- One failure domain and one backup path: the database's RPO/RTO is the platform's.
- The directory remains a table for sign-in by `HMAC(email)`; it no longer routes between homes.
- The `home_identity` check at start-up is replaced by the database's revision check.
- Tests run against one prepared test database per slot (ADR 0009 slots unchanged).
- Bringing back a second region needs a new ADR and a data model change.

## Rejected alternatives

- **Keep the two-home code disabled by configuration** (ADR 0090). Rejected by the owner: dead
  paths still cost reading, tests and reviews, and they invite mistakes.
- **One Valkey for the cache and the task streams.** Rejected: LRU eviction would drop task data.
