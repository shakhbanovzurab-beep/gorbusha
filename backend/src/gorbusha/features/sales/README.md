# sales

A store's consumer sales by channel (G3). External channels post a sale with
`Idempotency-Key`; the store reads the same rows with period, channel, search and keyset
paging, while only paid sales count in revenue and margin.

## Tables

`sales` and `sale_items`, company-isolated by the store's `org_id`. A sale carries its
channel (`telegram|site|retail|api`), status (`paid|pending|refunded`), customer, manager,
bot username, optional buyer contacts (`customer_phone`, `customer_username`,
`customer_address`), external id, idempotency key, request hash and the three money
totals. The number `ПР-NNNNN` comes from `sales_number_seq`.

## Ingestion

`POST /v1/open/sales` takes `Idempotency-Key` and requires `external_id`. A repeat with the
same key and payload returns the same sale; the same key with another payload is `422
idempotency_conflict`. An existing `external_id` is updated from the new payload. The
Telegram bridge is `POST /v1/open/sales/telegram`: the same ingest with channel `telegram`
and a required bot username.

Every created or updated sale publishes `sales.sale.recorded` in the caller's transaction.

## Reads

`GET /v1/sales` filters by `period` (0, 7, 30, …), `channel`, `q`, pages by a keyset cursor
and returns the totals of the filtered set. Pending and refunded counts are separate from
the paid revenue and margin. `GET /v1/sales/{id}/invoice` renders the sale's branded
inline PDF with the store card, buyer contacts, lines and total.

## Changes and deletion

`PATCH /v1/sales/{id}/status` changes one sale's status; a refund needs its reason.
`DELETE /v1/sales/{id}`, `POST /v1/sales/bulk/delete` and `POST /v1/sales/bulk/status`
remove one or several mistaken sales and their lines, or change several statuses at once,
publishing `sales.sale.deleted` or `sales.sale.recorded` per sale.

A deletion is final: in the same transaction every slice bound to `SALE_ORIGINS` deletes the record
the sale was written from, such as a Telegram request, so nothing can write the sale again.

`PendingSalePrices` keeps the sales with the status `pending`, of every channel, at the store's
current prices when the inventory announces them. It only updates existing sales; paid and refunded
ones never change
([ADR 0124](../../../../../docs/adr/0124-pending-sales-follow-the-store-s-prices.md)).

## Sold on demand (ADR 0125)

`STORE_SALES.pending_lines` and `names` give the inventory slice the units of unpaid requests and the names
goods were sold under, so it can list what the store has to buy.

## Frontend

`features/store-sales` reads the list and maps the API rows to its existing table and sheet.
The Telegram banner uses the bot username stored on the sale. Ingestion from the bot and
the open platform is a later client, not a UI action.
