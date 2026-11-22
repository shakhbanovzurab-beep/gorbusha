# API access and integrations

The API section of the settings in both panels (`/app` for a supplier, `/store` for a shop). It issues keys,
scopes them, sends webhooks, connects a Telegram bot, shows the request log and documents the open API. The
sample API below answers in development and in tests until the backend publishes the same routes.

## Accounts and isolation

Every request lives inside one account: a supplier or a shop. The path names the account
(`/api/api-access/{account}/…`) only so the cabinet can address it explicitly; the server must resolve the
account from the signed-in person and refuse one they do not belong to. Keys, logs, webhooks and the Telegram
connection of one account are never visible to the other. The sample API keeps two independent states and
enforces this by construction.

## Keys

| Method | Path | Meaning |
| --- | --- | --- |
| `GET` | `/api/api-access/{account}/keys` | Keys with prefix, scopes, status, last use and request count |
| `POST` | `/api/api-access/{account}/keys` | Create a key; the response carries the secret **once** |
| `PATCH` | `/api/api-access/{account}/keys/{id}` | Change name, scopes, limit or expiry |
| `POST` | `/api/api-access/{account}/keys/{id}/revoke` | Revoke: every call with it fails at once |
| `DELETE` | `/api/api-access/{account}/keys/{id}` | Remove the key, keeping its requests in the log |

A secret looks like `sk_live_sup_…` or `sk_test_store_…`. Only a hash is kept; the prefix identifies the key in
the list. Scopes:

| Scope | Allows |
| --- | --- |
| `catalog:read` | Products, best prices, offers |
| `prices:read` / `prices:write` | Read price lists / upload and change prices |
| `stock:read` / `stock:write` | Read / update stock |
| `orders:read` / `orders:write` | Read / create and move orders |
| `suppliers:read` | Supplier directory (shop) |
| `stores:read` | Shops ordering from the supplier (supplier) |
| `webhooks:manage`, `telegram:manage` | Integration settings |

A supplier cannot receive shop-only scopes and vice versa; the server rejects an unknown scope pair. Limits:
60, 300, 600 or 3000 requests per minute; above it the API answers `429 rate_limited` with `Retry-After`.

## Open API

All routes take `Authorization: Bearer <secret>` and answer JSON. Errors use the cabinet's error envelope:
`{ "error": { "code": "…" } }`.

| Method | Path | Scope |
| --- | --- | --- |
| `GET` | `/v1/open/catalog/products?query=&supplier_id=&limit=&cursor=` | `catalog:read` |
| `GET` | `/v1/open/catalog/stock?sku=A,B` | `stock:read` |
| `GET` | `/v1/open/prices` | `prices:read` |
| `PUT` | `/v1/open/prices/{sku}` — `{ "price": 67900 }` | `prices:write` |
| `PUT` | `/v1/open/stock/{sku}` — `{ "stock": 8 }` | `stock:write` |
| `GET` | `/v1/open/orders?status=&since=&limit=` | `orders:read` |
| `POST` | `/v1/open/orders` — supplier, items, comment | `orders:write` (shop) |
| `PATCH` | `/v1/open/orders/{id}` — `{ "status": "confirmed" }` | `orders:write` |
| `GET` | `/v1/open/suppliers` | `suppliers:read` (shop) |
| `GET` | `/v1/open/stores` | `stores:read` (supplier) |

`POST /v1/open/orders` accepts `Idempotency-Key`; a repeat with the same key returns the first order instead of
creating a second. Lists use a cursor (`next_cursor`) and never page by offset.

## Webhooks

`GET/POST /api/api-access/{account}/webhooks`, `PATCH/DELETE …/{id}`, `POST …/{id}/test`,
`GET …/{id}/deliveries`.

A delivery is `POST` with JSON, headers `X-Shosai-Event`, `X-Shosai-Delivery` and
`X-Shosai-Signature: t=<unix>,v1=<hex>`, where the hex is `HMAC-SHA256(secret, "<t>.<body>")`. The receiver
verifies the signature and answers 2xx. Other answers are retried with backoff, up to three attempts; every
attempt is visible in the delivery history with its code and duration. Events:

- `catalog.price_changed`, `catalog.stock_changed`, `price_list.updated` — for shops following a supplier;
- `order.created`, `order.status_changed` — for suppliers following their queue, and for a shop following its
  own orders.

In the sample API a price or stock update through the open API, and a new order, create deliveries immediately.

## Telegram

`GET/PUT/PATCH/DELETE /api/api-access/{account}/telegram`.

The bot token and chat id are checked (`getMe` on the server; the sample checks the token shape). The connection
stores only a token prefix, its webhook secret prefix, the chosen events and the last update. Two modes:
`webhook` (Telegram calls `/v1/telegram/webhook/{account}`) and `polling` (the worker pulls updates, for a host
without a public domain). The bot is a channel over the same API: a supplier's bot uploads prices and stock, a
shop's bot receives price lists and creates orders; both receive status events. The sample exposes the same
connection state to the cabinet and simulates the connected bot, so the section is testable without a real bot.

## Logs

`GET /api/api-access/{account}/logs?key_id=&status=all|success|error&q=`.

Each external call is recorded with its key, method, path, status, duration, error code and a request id.
Unauthenticated calls are rejected before any data is read; the sample keeps a bounded log (500 rows) and the
log survives key deletion for audit.

## Flow to the backend

The sample API (`src/features/api-access/mocks/`) implements the whole contract, including scope checks, rate
limits, logs and webhook delivery simulation. The production backend must publish the same paths, keep the
account and key rules in the server, store only key hashes, and deliver webhooks from the worker role. Until
then the cabinet works against this sample, as every other slice does before its backend endpoints exist.
