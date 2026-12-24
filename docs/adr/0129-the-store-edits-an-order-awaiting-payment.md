# ADR 0129 — The store edits an order that awaits payment

- **Status:** accepted on 2026-12-24 with the owner's order to build and release it.
- **Builds on:** [ADR 0124](0124-pending-sales-follow-the-store-s-prices.md).

## Context

A buyer sends a request through the Telegram bot and then agrees with the store on fewer units or another
good. The store could only delete the sale and ask the buyer to order again. The owner asked for the
composition of a buyer's order to be editable, with the bot fully in step.

## Decision

1. **`PUT /v1/sales/{sale_id}/items` replaces the whole composition.** Existing lines are named by id with a
   quantity, added goods by SKU; a line left out is removed. At least one line stays.
2. **Only a sale awaiting payment is edited**, of any channel. A paid sale has already reduced the stock and
   entered the revenue; the store returns it to `pending` first.
3. **The server sets prices.** Kept lines keep their price and cost. An added good takes the store's current
   price in the same transaction (`STORE_PRICES`); without a price it is refused. A pending sale follows the
   store's prices (ADR 0124), so a price typed into one order would be lost at the next price change.
4. **The request changes in the same transaction.** `SaleOrigin.sale_edited` gives the showcase's request the
   same lines and total under the account's trade lock. A later status change from the bot therefore writes
   the edited lines back to the sale, not the old ones.
5. **The buyer is told by a message.** The transaction writes `shop_bot.order.items_changed`; its consumer
   queues a task that sends the request as it stands then. Telegram is never called inside the transaction,
   and saving does not wait for it. A cancelled, finished or deleted request sends nothing.
6. **A stale screen is refused.** Every edit gives the lines new ids, so an edit that names old ones answers
   409 `sale_changed` and the cabinet shows the current composition.

## Consequences

- An unchanged composition writes nothing and sends nothing.
- Stock does not limit an edit: the cabinet shows what is in stock, and the store may order the rest. Such
  units appear in the purchase needs of ADR 0125 like any other pending sale.
- A message Telegram refuses, for example from a buyer who blocked the bot, is not repeated; the request in
  «Мои заказы» still shows the new total.

## Alternatives rejected

- **Editing the bot's request and mirroring it to the sale:** sales of other channels have no request.
- **Sending the message from the HTTP request:** a slow Telegram would hold the save, and a crash after the
  commit would lose the message.
