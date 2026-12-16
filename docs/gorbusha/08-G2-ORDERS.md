# G2 — orders and drafts

**Goal:** a store collects a multi-supplier draft and sends it; a supplier processes the
resulting order to delivery; both see one truth.

**Depends on:** G1. **Blocks:** G3, G5, G6.

## Delivered

1. **Domain and tables.** Canonical statuses and the transition graph; drafts, draft items,
   orders, order items, events and reservations; store/supplier isolation; shared order
   number; `market_listings.reserved_stock` survives imports.
2. **Draft API.** One open draft per store, market quote at the supplier's sale price,
   merged supplier+product lines, quantity/comment edits, delete. A supplier cannot open a
   draft and a foreign store cannot read it.
3. **Send and split.** Re-quote, reserve supplier by supplier, create one order per supplier
   atomically, copy snapshots, record the event and mark the draft split. `409
   price_changed` and `stock_unavailable` reopen the draft. A retry returns the same orders.
4. **Projections.** `/v1/orders` lists and reads by the caller's side; the supplier advances
   the order, the store receives it; illegal transitions are `409`; cancellation releases.
5. **Events and audit.** `orders.order.created` and `orders.order.status_changed` in the
   caller's transaction; the timeline is append-only for the application; events carry ids
   and codes, never names or free text.
6. **Stock.** Delivery consumes the reservation, cancellation releases it, and a daily
   `orders.reservations.expire` sweep cancels orders left sent for seven days.
7. **Frontend.** `features/store-orders` uses `/v1/drafts` and `/v1/orders`; the market adds
   through the draft API; `features/commerce` reads the supplier projection; the editable
   draft price is gone — the supplier's price is authoritative. The app sends
   `X-Portal-Role` for the active panel.

## API surface

`GET/POST /v1/drafts`, `GET/PATCH/DELETE /v1/drafts/{id}`, `POST
/v1/drafts/{id}/items`, `PATCH/DELETE /v1/drafts/{id}/items/{item_id}`, `POST
/v1/drafts/{id}/items/bulk/{quantity,adjust,delete}`, `POST /v1/drafts/{id}/send`;
`GET /v1/orders`, `GET /v1/orders/{id}`, `POST /v1/orders/{id}/transition`, `POST
/v1/orders/{id}/cancel`.

## Deferred by design

- Payment is informational; no payment provider.
- The supplier/account directory and order chat remain in their own packages.
- Messaging links, analytics projections and the admin ecosystem read model are later
  slices; G2 stores the order truth they read.
