# orders

Store drafts and the one purchase order both sides see (G2). A store collects market
listings in one draft; sending it re-quotes, reserves stock and splits it into one order
per supplier. The supplier advances the order; the store receives it or cancels before
shipping.

## Tables

`order_drafts`, `order_draft_items`, `orders`, `order_items`, `order_events` and
`order_reservations`. Drafts are store-private. Orders, their items, timeline and
reservations carry both `org_id` (the store) and `supplier_org_id`, so one permissive
supplier policy sits beside company isolation. A restrictive read policy hides orders a side
has hidden, together with their items and events, from the application role's SQL and
analytics queries; the other side keeps its view, and the order's hiding update passes in its
own transaction through the marker's transaction timestamp. `order_events` is append-only for
the application. The order number is `ЗК-NNNNN` from `order_number_seq`.

## Lifecycle

`sent → processing → packed → shipped → delivered`; either side may cancel `sent`,
`processing` or `packed`. The store may cancel early and receive a shipped order. Every
transition appends a timeline event and publishes `orders.order.status_changed`; creation
publishes `orders.order.created`.

## Source

Every order carries `source`: `cabinet` when the store sent the draft from its panel,
`api` when the open API created it. The supplier's «Продажи» page splits its incoming
orders by this field, so the queue from the cabinet and the integration channel stay two
readable lists over the same order store. Telegram showcase requests are not purchase
orders: they live only in `/store/sales` as `channel=telegram` sales.

## Stock

The catalogue owns `market_listings.reserved_stock`, exposed through the `catalog.market_stock`
port. Sending is one transaction (ADR 0114): it takes the catalogue locks of the suppliers in the
order of their ids, reserves, writes the orders and closes the draft, or leaves everything as it
was; a price change or shortage reopens the draft. Cancellation releases, delivery consumes `stock` and
`reserved_stock` together, and a daily sweep cancels orders left `sent` for seven days.
An import overwrites `stock` but not reservations, and a listing with held units stays.

A line may name the country it is bought from (`country`, ADR 0125): the same product from two countries is
two lines, each quoted, held and delivered from its own country. Null means the listing's best offer, an
empty string the offers without a country.

## Realtime

After an order is created (a draft sent from the cabinet, by Leo or through the open API)
the slice publishes `order.created`, and after a status change `order.status_changed`
(order id, status, payment), to the account topics of both the store and the supplier on
Valkey. Either side reads its account stream through `GET /v1/orders/events` (SSE,
heartbeat every 20 s) for as long as its panel is open, so a new order reaches the
supplier's order list, sidebar counter and dashboard at once. A lost frame costs a refetch, never a status; the database stays
the source of truth, and the store's and supplier's periodic refreshes remain the fallback.

## Routes

`/v1/drafts*` for the store, and `/v1/orders*` for both projections. The history is read in pages
with its filters, counts and totals computed by the database; it is never sent whole. `GET /v1/orders/events`
is the SSE stream of status changes for the active panel's account. `POST
/v1/drafts/{id}/send` is idempotent: a repeat returns the orders the first send created.
`POST /v1/drafts/{id}/items/bulk/{quantity,adjust,delete}` changes or removes many draft
lines atomically; ids that are already gone are ignored, so a retry is safe.
`DELETE /v1/orders/{id}`, `POST /v1/orders/bulk/delete` and `POST
/v1/orders/bulk/transition` let either side hide its own view of orders or move several
orders at once, skipping transitions the state machine refuses. `GET
/v1/orders/{id}/invoice` renders a branded inline PDF invoice with both parties, the
order's lines and totals for the visible order. Hiding is side-local: the
order, its reservations and its timeline stay for the other side, and the other side can
keep working it. The caller names the panel with `X-Portal-Role`.

## Purchases of a store that sells on demand (ADR 0125)

`STORE_PURCHASES.open_purchases` counts the units on their way and in the open draft. When a store removes
orders from its list, `PURCHASE_REMOVALS` tells the inventory slice in the same transaction: afterwards row
security hides the orders from the store.
