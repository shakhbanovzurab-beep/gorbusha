# Orders API

## Store

`features/store-orders` keeps its UI shapes but reads the account API:

1. on mount, `GET /v1/drafts` and `GET /v1/orders` fill the list; the open draft is the
   active basket;
2. adding from the market calls `POST /v1/drafts` once, then `POST /v1/drafts/{id}/items`
   with `supplier_id`, `catalog_product_id` and quantity;
3. quantity and line removal use the draft item routes; several selected lines change or
   disappear with one `POST /v1/drafts/{id}/items/bulk/{quantity,adjust,delete}` call; the
   price is the supplier's sale price and is no longer editable;
4. `POST /v1/drafts/{id}/send` returns the created orders and the list reloads.

Calls send `X-Portal-Role: store`.

## Supplier

`features/commerce` reads `GET /v1/orders` and moves an order with
`POST /v1/orders/{id}/transition`; cancellation uses the same route with `cancelled`.
Calls send `X-Portal-Role: supplier`.

The API is the source of truth for statuses and totals. Both sides use the same names:
`sent` — «Отправлен поставщику», `processing` — «Подтверждён», `packed` — «Собирается»,
`shipped` — «В пути», `delivered` — «Получен», `cancelled` — «Отменён».

Both screens also listen to `GET /v1/orders/events` (SSE): a status change made by one side
updates the other side's list, counters and open order card inline without a reload. After a
reconnect the screen reloads the list because frames of the gap are lost; the existing
periodic refresh stays as a safety net. The event carries the order id, its new status and
payment state.
