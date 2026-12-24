# ADR 0130 — A supplier sees every position of its price list

- **Status:** accepted on 2026-12-24 with the owner's order to show the supplier all 1 063 positions and release it.
- **Amends:** the product key of G1 and the bulk body of [ADR 0089](0089-catalog-bulk-snapshot.md).

## Context

One price list gave a store 1 063 positions and its supplier 775. Three causes added up. The supplier's
screen showed a line per product and folded its countries into it. The import kept one offer per product and
country, so 12 rows with the same name and another SKU vanished without a word, with their own prices. A model's
column plan for one sheet pointed at the wrong column, so its only row lost the price.

## Decision

1. **The supplier works with positions.** The catalogue, its sheet, filters, selection, export and the
   dashboard's count have one line per offer: country, price, stock, SKU. The product's card still gathers all
   its offers.
2. **Another SKU under the same name in the same country is another product.** A second offer in one country
   would pool the stock of both and sell the dear one at the price of the cheap one. A separate product keeps its
   own price, stock and reservation, and nothing that reads the market changes. Its key is the plain key plus
   the SKU. Later files look for the SKU first, so their order does not matter.
3. **A repeat is reported.** A SKU listed again in one country, as a later delivery is, still gives one
   position: the first row stands. The import counts the others as skipped and names them in its errors.
4. **The code checks a block plan.** When its own reading finds a price on more lines than the model's plan
   does, the sheet is read by the code. Cached plans are checked too.

## Consequences

- No migration. A list imported earlier gains the lost rows when it is read again.
- A store sees two lines with one name when a supplier sells two articles under it. Their SKUs and prices
  differ, as in the price list.
- Later deliveries of one SKU are not shown by date. That needs a date on the offer and is a separate decision.
