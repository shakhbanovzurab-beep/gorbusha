# ADR 0125 — A store sells the suppliers' goods on demand

- **Status:** accepted on 2026-12-23 with the owner's order to release it as Beta.
- **Amends:** the tool list of [ADR 0083](0083-work-tool-module-toggles.md) and the assortment read of the
  inventory slice.
- **Amended by:** [ADR 0128](0128-suppliers-goods-find-the-store-s-categories.md) — how a good gets its category.

## Context

A store could sell only what it had bought or typed in by hand. The owner wants a store to show the
suppliers' assortment in its own showcase with its own prices, and to buy a unit only after its buyer has
ordered it. The same good of several suppliers, and the store's own unit of it, must be one position:
10 units at a supplier and 1 on the store's shelf show as 11, however many times the supplier updates.

## Decision

1. **The suppliers' stock is read, never copied.** The catalogue slice publishes `MARKET_SUPPLY` over the
   view `market_supply`. The inventory slice merges it with the store's goods on every read. Nothing is
   added to a stored number, so an update cannot be counted twice, and prices, units and availability are
   current without a job.
2. **One key per good.** `GB-` and 12 hexadecimal digits of a hash over brand, model, memory, colour and
   country. The store's own good gets its key from its name and characteristics. An own good without a
   country is not merged: the screen names the countries the suppliers sell it from and offers to set one.
   Every country of a supplier's product is a listing of its own, at that country's price and stock. The
   offer that speaks for a country is the one the catalogue shows for it.
3. **One supplier per position:** the one the store prefers, otherwise the cheapest with units left.
4. **The price of a position** is its fixed price, its own markup or the store's general markup over the
   chosen supplier's price, in this order. A supplier's units are not offered below their cost.
5. **The store's own balance may be negative.** Units sold before they were bought are a debt: units on
   their way cover it first, the supplier's stock next. `GET /v1/store/supply/needs` lists what to buy, and
   the store puts it into its purchase draft with one button. Nothing is sent to a supplier by itself.
6. **The switch opens and closes the account.** Turning the tool on or off, or removing a position, neither
   invents a debt out of old sales nor forgets a unit. Goods sold before the tool was on are not needs.
7. **A removed purchase order settles in its own transaction** through the port `PURCHASE_REMOVALS`: row
   security hides the order from the store right after, so a later event could not read its lines.
8. **The switch is an account tool**, `on_demand`, for stores only and marked Beta. A tool map saved without
   the key keeps its state, so an older cabinet cannot turn the broadcast off.
9. **An order names the country.** A draft line, an order line and a reservation carry it, the price is
   quoted for it, and the units are held and delivered from that country's offers. An order that names no
   country, as from the catalogue's card, takes the listing's price and is counted against the country of
   its best offer. The inventory slice knows a bought product by `good_id`: the product's own id without a
   country, a derived id with one.
10. **Leo sees the merged goods** and tells own units from a supplier's. A rule that counts from the current
   price skips a supplier's good, since a fixed number would stop it following the supplier.

## Data

`store_supply_settings` (switch, scope, suppliers turned off, categories), `store_supply_goods` (decisions
about one good) and `store_supply_links` (which good every ordered product was). All three are isolated by
account with row-level security. The view shows only roubles and active suppliers.
`market_listings.reserved_countries` says which part of the listing's reservation orders hold by country.

## Consequences

- A pending request does not reserve a supplier's units: two stores may sell the last one, and the needs
  list then shows it as missing.
- A supplier that states no stock gives 0 units.
- A product bought from a named country shows its SKU with the country's code: suppliers often have one SKU
  for every country, and the store's sales are counted by SKU.
- If a supplier's price list loses units of a country between the order and the delivery, the delivery takes
  what that country has and leaves the other countries' units on sale.
- An order from the catalogue's card still names no country.
- A supplier's new price reaches sales already awaiting payment at the store's next price change.
- An order the store removed from its list no longer counts as being on its way.
- The market is read once per change of it in each process; a fingerprint counted by PostgreSQL in the
  caller's transaction decides whether the cached listings still hold. Its cost on a large market has not
  been measured yet.

## Alternatives rejected

- **Copying the suppliers' goods into the store's products:** needs a sync job, and every missed or repeated
  run would leave a wrong or doubled stock.
- **Ordering from the supplier automatically on a sale:** spends the store's money without its decision.
