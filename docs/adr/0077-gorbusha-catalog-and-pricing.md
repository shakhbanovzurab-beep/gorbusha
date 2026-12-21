# ADR 0077 — Gorbusha catalogue, vendors and sale-price listings

- **Status:** proposed; needs the owner's confirmation (GB-D3 in [06-DECISIONS.md](../gorbusha/06-DECISIONS.md)).
- **Packages:** `catalog`, `accounts`, `files`, `analytics`, `billing`, `api_access`.
- **Context documents:** [functional map](../gorbusha/01-FUNCTIONAL_MAP.md) §3.2, §4.1; [target architecture](../gorbusha/03-ARCHITECTURE.md) §6.3, §7.2; [API contracts](../gorbusha/04-API_CONTRACTS.md) §4.

## Context

The supplier cabinet and the store market both render a catalogue built from the same demo price lists. The
supplier sees purchase prices, supplier offers, markup, sale price and margin. The store market also renders
`CatalogOffer.price` — the purchase price — and the same supplier names. The demo data is shared, so the
boundary between the two sides is invisible.

Production requires the opposite: a supplier's cost and markup are its private commercial data; a store buys at
the supplier's sale price. The frontend already models the supplier's catalogue (offers → best purchase →
markup → sale → margin) and the store's market (best offer, supplier, stock), so the model exists; only the
price boundary and the ownership of the data are missing.

## Decision

1. **A supplier account owns its upstream vendors, price lists, canonical products, offers and markup.**
   An upstream vendor is a source of purchase prices, not a platform account.
2. **Canonical products are per supplier account**, keyed by `brand|normalize(name)` (trim, collapse spaces,
   lowercase). Offers from every price list merge into one product; the cheapest offer is the best purchase.
3. **Price-list kinds** are `price` (full table), `preorder` (no stock/SKU) and `stock` (availability, no
   quantities). Imports are asynchronous, validated and atomic per list.
4. **Markup precedence** is per-product override → product rule → category rule → vendor rule → all rule;
   highest priority within a scope. Sale price is `round(purchase × (1 + percent/100))` or `purchase + fixed`,
   never below zero (amended by [ADR 0108](0108-percentage-markup-rounding.md): a percentage markup rounds
   the final price up to the nearest 50 roubles).
5. **A listing is the published projection**: the supplier's best offer for a product plus the markup, with
   sale price, stock, SKU, category and supplier profile. **Only listings are visible to stores.**
6. **The store market never selects purchase price or markup.** The market row's `price` is the sale price.
7. **The category classifier is backend domain code**, not a frontend rule; the frontend copy is removed when
   the API ships.
8. **A supplier's price history** is kept per price-list version for 12 months in monthly partitions; older
   versions are archived to S3.

## Consequences

- A `market_listings` projection and a recompute task on import/markup change.
- The store market contract changes from purchase price to sale price; the frontend data source changes, not
  the UI.
- Supplier cost data cannot leak through the market, analytics or the open API; isolation tests cover it.
- Price-list parsing becomes a first-class worker path (xlsx/xls/csv, three strategies, error report).
- Analytics can compute margin only on the supplier side; the store sees its purchase totals, not the
  supplier's margin.

## Alternatives Considered

- **Stores see purchase prices and negotiate.** Destroys the supplier's margin; not in the product.
- **One global product table without supplier isolation.** Leaks cost data across accounts.
- **A manual "publish" step per product.** No UI; would add work the supplier did not ask for.
- **Keep the demo shared data.** Not a production model; violates tenant isolation.

## Revisit When

- A supplier needs several storefronts or price lists per store segment → a listing per segment, not a global
  price.
- A supplier wants to hide products → a `published` flag/listing state (no UI today).
- The owner defines departments/directions for analytics → a separate dimension model, not a catalogue field.
