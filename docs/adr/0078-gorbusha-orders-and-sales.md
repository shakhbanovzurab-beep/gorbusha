# ADR 0078 — One Gorbusha order store, price authority and stock reservations

- **Status:** proposed; needs the owner's confirmation (GB-D4, GB-D5 in [06-DECISIONS.md](../gorbusha/06-DECISIONS.md)).
- **Packages:** `orders`, `sales`, `catalog`, `messaging`, `analytics`, `api_access`.
- **Context documents:** [functional map](../gorbusha/01-FUNCTIONAL_MAP.md) §3.2–§3.3, §4.2–§4.3; [target architecture](../gorbusha/03-ARCHITECTURE.md) §6.4–§6.5, §7.3, §8.3; [API contracts](../gorbusha/04-API_CONTRACTS.md) §5–§6.

## Context

The frontend has two order models:

- `commerce`: the supplier's incoming orders, statuses `new|processing|packed|shipped|delivered|cancelled`;
- `store-orders`: the store's purchase orders, statuses `draft|sent|confirmed|shipped|delivered|cancelled`,
  a draft that may contain several suppliers and splits on send.

They describe the same transaction from two sides. The admin dashboard even treats them as two flows and two
datasets. The store's draft editor lets the buyer change the unit price; no server-side authority exists.

Gorbusha also has **sales**, which are the store's sales to consumers, not purchases.

## Decision

1. **One order store.** An order has one store account and one supplier account. A draft belongs to one store
   and may contain lines from many suppliers; sending creates one order per supplier atomically.
2. **Canonical statuses** `draft|sent|processing|packed|shipped|delivered|cancelled`; each side gets its own
   labels and allowed transitions. `draft` and `split` are store-only. The frontend enums map to the canonical
   set.
3. **The listing price is authoritative.** The store cannot submit an arbitrary unit price. Send revalidates
   every line against the current listing; a changed price is `409 price_changed` with the new price. The
   draft's editable price is removed or turned into a negotiation request, which needs its own flow/approval.
4. **Stock is reserved on send**, released on cancellation, consumed on delivery. An import overwrites the
   available quantity but never silently drops active reservations; a scheduled job expires stale
   reservations. The platform never oversells.
5. **Transitions are conditional updates** (`WHERE status = expected`) and write one `order_events` row with
   the actor. A retry is idempotent. The state graph is a domain function and is tested property-based.
6. **Cancellation:** the supplier may cancel before `delivered`; the store may cancel before `shipped`
   (recommended). A cancellation emits `orders.order.cancelled` and releases reservations.
7. **One order number sequence per home** (`ЗК-#####`), shared by both sides.
8. **Sales are a separate store read model.** They are recorded through the open API and the Telegram bot,
   deduplicated by `(store_account_id, external_id)` and `Idempotency-Key`; there is no manual sales form in the
   current frontend. Only paid sales count in revenue/margin.
9. **The admin dashboard shows one order funnel**, not two; the two current cards are the same orders.

## Consequences

- One migration, one set of indexes, one timeline, one audit; the supplier and store screens become
  projections.
- The draft editor's price input changes; `price_changed`/`stock_unavailable` must be handled by the frontend.
- Reservations add a partial unique/index and an expiry job; stock never goes negative.
- Sales need new scopes (`sales:read|write`) and a bot command; retail sales without an integration need a
  future manual form.
- Analytics reconciles one order source; no double counting.

## Alternatives Considered

- **Two order stores.** Duplicate status/labels, reconciliation and an inconsistent admin dashboard.
- **Client price.** A buyer could order at one rouble; a business/security hole.
- **No reservations.** Overselling under concurrency; a sent order can lose the last item while the supplier
  decides.
- **Reserve only on confirm.** The same oversell window; worse for the store.
- **Derive sales from purchases.** Wrong business meaning: purchases are not consumer sales.

## Revisit When

- A negotiation flow is requested → a first-class offer/counter-offer with supplier approval, not a free-form
  price.
- A store can order at a supplier-specific contract price → a price list per store segment, then the listing
  used at send.
- The owner wants manual sales entry → a frontend form and a `sales:write` cabinet route.
