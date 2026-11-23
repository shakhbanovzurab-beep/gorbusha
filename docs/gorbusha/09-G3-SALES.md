# G3 — sales

**Goal:** the store sees its consumer sales by channel; the data arrives from external
channels.

**Depends on:** G2. **Blocks:** G5 (sales scopes), G6 (store dashboard).

## Delivered

1. **Domain and tables.** `sales` and `sale_items`, channels `telegram|site|retail|api`,
   statuses `paid|pending|refunded`, external id and idempotency key unique per store,
   money totals and margin, company isolation and the `sales_number_seq` number.
2. **Read API.** `GET /v1/sales` filters by period, channel, search and keyset cursor and
   returns the totals of the same filters. Revenue and margin count paid sales only.
3. **Ingestion.** `POST /v1/open/sales` with `Idempotency-Key` and `external_id`; the same
   key and payload returns the same sale, the same key with a different payload is `422
   idempotency_conflict`, and an existing external id is updated. Each write publishes
   `sales.sale.recorded`.
4. **Telegram bridge.** `POST /v1/open/sales/telegram` is the same ingest with channel
   `telegram` and a required bot username; the row keeps the bot username the store shows.
   Connecting the real bot and API keys belongs to G5.
5. **Frontend.** `features/store-sales` reads the API, keeps the existing filters, totals and
   sale sheet, and shows the bot username from the stored sale. The demo file is gone.

## API surface

`GET /v1/sales`; `POST /v1/open/sales`; `POST /v1/open/sales/telegram`. Exact shapes are in
[04-API_CONTRACTS.md](04-API_CONTRACTS.md).

## Deferred by design

- Real Telegram credential/webhook and API-key scopes: G5.
- The store dashboard's sales card and the admin ecosystem read model: G6.
