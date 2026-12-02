# shop_bot

The public Telegram showcase of a supplier or a store (ADR 0081). The bot connection,
encrypted token and webhook live in `api_access`; this slice receives every verified update
first and answers while the showcase is enabled. When it is disabled, the previous staff
commands keep working.

## Scope

- A supplier shows its published listings at the sale price; a store shows its own
  assortment at the retail price. Purchase price, markup and internal ids never leave the
  platform.
- A buyer browses categories, adds goods to a basket, enters a name, phone and address and
  submits a request. No online payment.
- The manager receives the request in the configured Telegram chat and in the cabinet, moves
  it through `new → confirmed → packed → shipped → done` or cancels it; every change is sent
  to the buyer.
- The showcase is public: any Telegram user may browse and submit a request without a
  platform account.

## Tables

`shop_bot_settings`, `shop_customers`, `shop_carts`, `shop_cart_items`, `shop_orders`,
`shop_order_items`, `shop_sessions`. All rows are account-scoped with company isolation.
The request number comes from `shop_order_number_seq` (`БТ-00001`).

## Routes

- `GET /v1/shop-bot`, `PATCH /v1/shop-bot` — settings; the `team` permission.
- `GET /v1/shop-bot/orders`, `GET /v1/shop-bot/orders/{id}`,
  `PATCH /v1/shop-bot/orders/{id}` — requests; the `orders` permission.
- The bot itself speaks through `api_access`'s existing webhook and polling; no second
  webhook URL exists per token.

## Contracts

- `SHOP_BOT` — the handler `api_access` calls before its staff commands.
- `BOT_SENDER` — the sending transport `api_access` binds.
- `STORE_ASSORTMENT` — the store's public assortment, owned by `inventory`.
- `OPEN_CATALOG` — the supplier's published listings and categories, owned by `catalog`.

## Deliberately absent in this first release

Photographs, online payment, translations and a sync from a confirmed request to a sale or
a purchase order. The request is not an `orders` row and not a `sales` row.
