# 0082 — The store marks the supplier price up itself

- **Status:** accepted by the owner on 2026-12-05.
- **Context:** markup lived in the supplier's catalogue: a supplier set rules and the market
  exposed the resulting sale price. The owner moves the markup to the store: a store buys at
  the supplier's price and sets its own retail markup, and the Telegram showcase must show the
  marked-up price.
- **Amends:** [ADR 0081](0081-telegram-shop-bot.md) point 2 in one respect: the store's own
  markup is applied to the price before the bot sees it. The bot still receives no purchase
  price, no markup value and no internal ids — only the final retail price.

## Decision

1. A store has one markup over purchase prices: a percentage or a fixed sum, stored in
   `store_markups` per account. `GET/PUT /v1/store/markup` reads and changes it.
2. A bought good without an explicit retail price is sold at purchase plus the markup. The
   store's explicit retail price on the product wins over the markup.
3. The market catalogue applies the same markup to the supplier's price in the cabinet, in
   the export and in the Telegram showcase; the supplier's price stays visible as the cost.
4. The supplier's own markup rules remain an internal catalogue concern. A store never sees
   them and never sees purchase prices; it sees the supplier's sale price and adds its own
   markup.
5. The markup is account-scoped by row-level security and follows the same retention as
   the store's other own rows (`store_products`); the account-data registry gains it with
   the store data package.

## Consequences

- New table `store_markups` with company isolation and grants.
- `StoreProducts.assortment` computes the retail price from the markup when no explicit one
  is set; `StoreAssortmentReader` and the shop bot inherit it without a second calculation.
- The cabinet's store catalogue gets a «Наценка» tab and shows both the supplier price and
  the marked-up sale price; the export writes the marked-up price.
