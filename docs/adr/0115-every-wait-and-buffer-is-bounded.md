# ADR 0115 — Every wait and every buffer has a limit

- **Status:** accepted by the owner on 2026-12-23 with the platform audit
  ([report](../qa/platform-audit-2026-12-23.md)).
- **Amends:** [ADR 0065](0065-freeze-the-startup-heap.md) (memory of a process),
  [ADR 0089](0089-catalog-bulk-snapshot.md) and
  [ADR 0097](0097-identical-products-by-every-characteristic.md) (when a snapshot is rebuilt),
  A14 of [the meetings slice](../plan/slices/meetings.md) (the edge's inner hop).
- **Context documents:** [target architecture](../design/ARCHITECTURE.md) §4.3, §13;
  [load testing](../runbooks/load-testing.md).

## Context

Load and failure runs on the production limits found places where one client, or one silent service,
stopped the whole platform:

- nine unfinished uploads of 31 MB, sent without signing in, filled the edge's memory and killed it;
- four JSON bodies of 30 MB to the sign-in route killed the API process, because a body is parsed
  before anybody is authenticated;
- about a hundred clients reading a catalogue slowly killed the edge;
- ten stores opening the catalogue right after an import built the same snapshot ten times and
  killed the API;
- when PostgreSQL went silent without closing connections, requests waited without end:
  `statement_timeout` is kept by the server, and the server was what had gone silent.

## Decision

1. **The edge keeps bodies on disk, not in memory.** Request bodies and answers for slow clients go to
   the `edge-buffers` volume. A route accepts 4 MB; the few that need more are listed by name and have
   their own size and connection limits. The hop between the SNI stream and the HTTPS server is a unix
   socket with a 64 KB buffer instead of `127.0.0.1:8444`.
2. **Large bodies share one budget in the API.** Bodies above 256 KB take their size out of 32 MB per
   process before the first byte is read; after 5 s of waiting the client gets 503 with `Retry-After`.
3. **The client ends every exchange with the database** 2 s after `statement_timeout` at the latest,
   closes that connection and answers 503. PgBouncer finds a silent server by TCP keepalive.
4. **One build of a snapshot at a time.** Requests that need the same snapshot share one computation.
   Its fingerprint covers transactions that commit out of order, and changes of a supplier's profile.
5. **Heavy libraries load on first use**, and the garbage collector's first threshold is raised after
   start: a ready API process holds 330 MB instead of 374.
6. **The API's container has 512 MB, the edge's 256 MB**: the measured peaks under overload are
   424–485 and about 190. No container has kernel capabilities or more processes than it needs.

## Consequences

- Overload is answered with 503 and `Retry-After`, and the process survives it. One API process gives
  about 45 requests a second of the usual cabinet mix; more needs a second process and a second core.
- A new route with a body over 4 MB must be added to the edge's list; without it the edge answers 413.
- A production host needs 256 MB more for the two containers' limits. They are limits, not
  reservations: at rest the use is lower than before.
