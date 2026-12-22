# G6 — Analytics and the three dashboards

**Goal:** the supplier, store and operator dashboards show truthful, fast numbers from one
derived read model, and every number can be rebuilt from orders, catalogue and sales.

**Depends on:** G1–G3. **Blocks:** nothing; G9 adapts the remaining operator cards.

## Delivered

1. **Daily account projection.** The new `analytics` slice owns `analytics_account_daily`,
   `analytics_order_funnel`, `analytics_catalog_health`, `analytics_ecosystem_daily` and
   `analytics_projection_state`. Orders, the catalogue and sales are read through their
   slices' analytics ports, never by importing their tables. A business day is rebuilt from
   source; running it twice writes the same rows once.
2. **Events mark days, not rows.** `orders.order.created`, `orders.order.status_changed`,
   `catalog.price_list.updated`, `catalog.price_changed`, `catalog.stock.changed` and
   `sales.sale.recorded` write one `pending:<day>` marker in the delivery transaction. The
   `analytics.pending.refresh` job consumes markers and rebuilds; a late order status change
   carries the order's own `created_at`, so the right day is rebuilt.
3. **Supplier dashboard.** `GET /v1/analytics/dashboard?period=day|week|month|year` returns
   the revenue points/total/previous/delta, average per day and per order, order count,
   margin, catalogue freshness/out-of-stock, order statuses and top stores/categories/
   products. Employee, department and direction dimensions have no source (GB-D10): the
   answer has `dimensions: null`, the old filters and cards are gone.
4. **Store dashboard.** `GET /v1/analytics/store?period=7|30|90|all` returns spend points,
   total/previous/delta, active/shipped/draft orders, supplier count, average order,
   out-of-stock, top suppliers, categories, recent orders and the attention counters.
5. **Operator ecosystem.** `GET /v1/admin/analytics/ecosystem?period=7d|30d|90d|all`, behind the
   admin session, reads a combined EU row rebuilt from both homes. One order funnel replaced
   the two duplicate cards; an order is counted once even though both its store and supplier
   see it in their own homes.
6. **Rebuild and reconciliation.** `gorbusha analytics rebuild --days N` rebuilds and reconciles on demand; a nightly job rebuilds the last 30 days per home, then
   compares each day's store purchases/revenue and supplier revenue with the source. A
   disagreement increments `gorbusha_analytics_projection_drift_total`, writes
   `analytics_projection_state` with `state=drift`, emits `analytics.projection.drift`
   (answer: one silent ticket in the monitoring chat) and rebuilds the day. A later clean run
   writes `state=ok`.
   Both sides follow one rule: a store's row holds what it bought and its own sales, a supplier's
   what it sold, and an order a store sent to itself is in neither — until 2026-12-22 the
   reconciliation counted such an order and reported the same day as a drift every night.
7. **Frontend.** `/app/dashboard`, `/store/dashboard` and `/admin/dashboard` read the three
   routes through TanStack Query; the demo revenue records, the demo spend series and the
   demo ecosystem report are deleted. The supplier dashboard gained period tabs on the store
   side and ranked widgets by stores, categories and products; the admin panel has one order
   funnel. The generated OpenAPI client and the route snapshot were regenerated.

## Tables and isolation

| Table | Home | Isolation |
|---|---|---|
| `analytics_account_daily` | both | company isolation on `account_id` |
| `analytics_order_funnel` | both | company isolation on `account_id` |
| `analytics_catalog_health` | both | company isolation on `account_id` |
| `analytics_ecosystem_daily` | EU | operator-only platform row; no account id, no personal data |
| `analytics_projection_state` | both | platform bookkeeping; pending days, last run, drift detail |

The migration also adds `order_items.cost`, the supplier's purchase price snapshotted when
the order is sent, so the supplier margin is the order's own margin, not today's listing.

## Verified

- Backend: daily totals match the seeded orders and catalogue; two rebuilds write the same
  rows; a foreign store cannot read or write another account's day; a deleted source order is
  found by reconciliation, counted in the metric, written to the outbox as
  `analytics.projection.drift`, and the day is rebuilt to the reduced totals; a second clean
  run returns zero and writes `state=ok`; the ecosystem counts two orders from two suppliers
  as two orders and three units, not double; the supplier and store contracts omit nothing
  the panels read.
- Frontend: **554 tests**, typecheck, React Doctor **100**, build; mapper tests cover decimal
  strings, dates and the one-funnel statuses. The production build contains no dashboard
  mocks.
- The public route snapshot, OpenAPI document, generated client and alert runbook were
  regenerated/updated in the same change.

## Deferred by design

- Employee, department and direction dimensions await a data source and its UI (GB-D10).
- The ecosystem row is rebuilt on a five-minute loop and nightly; an operator action that
  needs a just-written order waits for that loop, not for a source-screen read.
- The metrics monitor for the drift counter is a follow-up in the observability package;
  the alert itself is the business ticket above.
