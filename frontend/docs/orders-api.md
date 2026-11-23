# Orders API

## Store

`features/store-orders` keeps its UI shapes but reads the account API:

1. on mount, `GET /v1/drafts` and `GET /v1/orders` fill the list; the open draft is the
   active basket;
2. adding from the market calls `POST /v1/drafts` once, then `POST /v1/drafts/{id}/items`
   with `supplier_id`, `catalog_product_id` and quantity;
3. quantity and line removal use the draft item routes; the price is the supplier's sale
   price and is no longer editable;
4. `POST /v1/drafts/{id}/send` returns the created orders and the list reloads.

Calls send `X-Portal-Role: store`.

## Supplier

`features/commerce` reads `GET /v1/orders` and moves an order with
`POST /v1/orders/{id}/transition`; cancellation uses the same route with `cancelled`.
Calls send `X-Portal-Role: supplier`.

The API is the source of truth for statuses and totals. `processing` and `packed` both show
as «Подтверждён» to the store; the supplier sees «В работе» and «Собран».
