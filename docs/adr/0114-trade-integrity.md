# ADR 0114 — One writer per supplier's catalogue, one transaction per order, nothing lost on the way

- **Status:** accepted by the owner on 2026-12-23 with the platform audit
  ([report](../qa/platform-audit-2026-12-23.md)).
- **Builds on:** [ADR 0089](0089-catalog-bulk-snapshot.md),
  [ADR 0097](0097-identical-products-by-every-characteristic.md).
- **Context documents:** [Gorbusha architecture](../gorbusha/03-ARCHITECTURE.md) §6.3–6.4, §9;
  [catalogue README](../../backend/src/gorbusha/features/catalog/README.md).

## Context

The audit ran the trade paths concurrently and interrupted them in the middle. Each step was
correct alone, yet the result was wrong:

- a send interrupted between its transactions kept the stock reserved for an order nobody had, and
  left the draft stuck;
- a price-list import, a recompute and a delivery wrote the same listings in different orders: 78
  listings disagreed with their offers, and delivered units came back on sale;
- the import merged different products under one name: of one real list 518 rows were lost;
- Telegram updates were told apart by the highest number seen, so one that came behind a later one,
  or after a quiet week, was dropped;
- a task lost after its short retry window left an import or an export "in progress" for good;
- a saved markup rule reached the storefront only if the task queue answered at that moment.

## Decision

1. **One writer per supplier's catalogue.** Every change of offers, stock, markup results or listings
   first takes the supplier's advisory transaction lock. Several suppliers are locked in the order of
   their ids, listings after that in the order of their products. No path takes them otherwise.
2. **A listing's stock is the sum of its offers.** What orders hold is kept apart in `reserved_stock` and
   is never dropped while an order holds it, even when the product leaves the price list.
3. **An order is sent in one transaction**: reservations, orders, numbers, the draft's state and the
   outbox events commit together or not at all. The same holds for a bot request and its sale.
4. **Strict product identity at import.** Two rows are one product only when every known characteristic
   agrees; an unknown word keeps them apart. A missed merge is repaired by the next list; a false one
   loses a supplier's goods.
5. **A change that others must follow is an event in the same transaction.** `catalog.markup.changed`
   is written with the rule; its consumer rebuilds the listings.
6. **A Telegram update is confirmed only once it is handled**, and is remembered by its own key, so a
   repeat does nothing. One that breaks its handler is logged and remembered too: it must not hold the
   queue behind it.
7. **Unfinished file work is found by a tick.** `catalog.recover_jobs` and `inventory.recover_imports`
   send a lost import again after 10 minutes and close it with a message after 45; an export is closed
   after 35. A run whose file was replaced meanwhile writes nothing.
8. **The loser of two equal inserts gets 409**, and a broken connection, a serialization failure or a
   deadlock gives 503 with `Retry-After` — never 500.
9. **An order history is read in pages**, on the server and in both cabinets; counts and totals come
   from the database.

## Consequences

- Writers of one supplier wait for each other. An import holds the lock for the time of its write, not
  of its parsing; different suppliers do not meet.
- Listings merged wrongly before this change are separated by the supplier's next import.
- `scripts/load/invariants.sql` states these rules as queries. It runs against the load stand after
  every trade run, and each of them must find nothing.
- Foreign keys that a deletion follows have their indexes: erasing 1 000 messages took 45 s, now 29 ms.
