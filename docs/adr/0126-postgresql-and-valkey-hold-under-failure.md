# ADR 0126 — PostgreSQL and Valkey hold under failure

- **Status:** accepted on 2026-12-23 with the owner's order to repair both and prove it by failure.
- **Amends:** F4-D2 (one Valkey container), the row "Valkey" of the target architecture (§4.1, §18).

## Context

An audit and a week of production metrics showed:

- Valkey was one container. In hours when the host ran short of memory it stopped answering in time:
  3 657 refused task calls and 521 failed locks in a week. On 19 December the shared disk filled and it
  refused writes; on 21 December its log needed repair after the host reset. Nobody was told.
- The database server accepts 25 connections, while PgBouncer was allowed 80. Under load a migration
  could not open its own connection.
- An index could be built only by a migration that stopped writes to the table.
- Neither server had metrics: the managed database exports none.

## Decision

**Valkey**

1. **Two nodes and three sentinels** on the plane. Two agreeing sentinels promote the replica after the
   primary has been silent for 5 seconds. The configuration is `deploy/staging/valkey/`.
2. **The client asks the sentinels** for the primary at every new connection (`core/kv/primary.py`), all of
   them at once, so a dead sentinel costs no time. A client in use also asks twice a second and leaves a
   primary that was replaced: one that froze and woke up takes writes for ten more seconds and then erases
   them (10.4 s of writes lost before this check, at most 0.4 s after). `VALKEY_SENTINEL_URLS` turns this on; without it the
   client uses `VALKEY_URL`, as in development.
3. **A node learns its role at start**, from the sentinels first. A node that lost its data does not lead:
   it waits until the sentinels promote the other one, otherwise the replica would copy an empty database.
   The same holds for a node whose log is damaged: Valkey 9.1 leaves a run of zeros in it after a full
   disk and cannot start from it. The node copies the other one; with no other primary it keeps the file.
4. **Its own disk for each node**, reserved in full, so a full shared disk no longer stops the queues.
5. **Memory the host takes last:** no swap, `memory.low`, the last place in the kernel's kill order, and
   `vm.overcommit_memory=1` for the rewrite of the log. The backend roles keep 160 MB each the same way: a role
   pushed into swap misses its own 50 ms deadline, and the queue looks unavailable while Valkey is well.
6. **Narrow rights.** The application cannot administer the server (`CONFIG`, `FLUSHALL`, `KEYS`, roles);
   the replica, the sentinels and the health check have users of their own.
7. **A planned switch is coordinated** (`failover.sh`): the primary stops taking writes until the replica has
   them all. It costs about a second and loses nothing; the plain `SENTINEL FAILOVER` lost up to 11 s of writes.

**PostgreSQL**

8. **PgBouncer opens at most 15 connections** of the server's 25. Requests wait there up to 10 seconds;
   migrations and people keep room.
9. **Indexes on tables in use are built concurrently** (`core/db/migration_indexes.py`). A broken build is
   dropped and started over. A test reads the SQL every revision after `d8f2b6c4a1e7` ran and fails on a step that
   blocks or rewrites an existing table.
10. **A migration waits 2 seconds for a lock**, lets the queue go and tries again up to five times.
11. **One new index**, `store_price_list_products (product_id)`: deleting 200 products took 172 ms and takes
    4 ms. The other foreign keys without an index of their own were measured and left alone: with four
    suppliers PostgreSQL 18 and later skip-scan the existing ones, and the gain is 0.03–0.07 ms a row.
12. **`work_mem` and `random_page_cost` stay as they are:** two rounds of load showed no difference.

**Both**

13. The scheduler reads the state of both servers for metrics; every process times its statements and logs
    the slow ones without values. The tickets are in `tickets-data.yml`, each with a promtool test and a
    runbook entry.

## Consequences

- A dead or frozen primary costs about 6 seconds without tasks and locks; before, a person had to act. No
  acknowledged write was lost on the stand, but replication is asynchronous: up to the last second may go.
  A lock may therefore be lost in a failover. Money and orders do not rest on it: PostgreSQL's constraints and
  row locks guard them.
- A full disk of the primary costs about 7 seconds: the server refuses writes and answers the sentinels with an
  error too, so after 5 seconds they promote the replica. The old primary comes back by itself once there is
  space. If the disk fills and frees again sooner, writes are refused until then and nothing is replaced.
- Both nodes share one host. This covers a process, a disk image or a container, not the machine.
- A release older than this ADR knows only the address of the first node: return the role to it before such
  a rollback ([runbook](../runbooks/staging.md#valkey)).

## Alternatives

- **Managed Valkey** at Timeweb: a separate machine, but the owner has not ordered one, and it offers no TLS.
  The client needs no change to move there.
- **Valkey Cluster:** sharding for data that takes 4 MB, and multi-key scripts would have to change.
- **`WAIT` after every write:** closes the lost second at the cost of a round trip in every task. Tasks that
  matter are written to the outbox in PostgreSQL first and are sent again.
