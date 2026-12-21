# ADR 0108 — Percentage markups round the price up to 50 roubles

- **Status:** accepted by the owner on 2026-12-21.
- **Amends:** [ADR 0077](0077-gorbusha-catalog-and-pricing.md) §4 (sale price formula) and
  [ADR 0082](0082-store-markup.md) §1–3 (the store markup uses the same formula).
- **Context documents:** [target architecture](../gorbusha/03-ARCHITECTURE.md) §7.2,
  [functional map](../gorbusha/01-FUNCTIONAL_MAP.md) §4.1,
  [catalog README](../../backend/src/gorbusha/features/catalog/README.md),
  [inventory README](../../backend/src/gorbusha/features/inventory/README.md).

## Context

The owner sets the rounding practice for every price formed with a percentage markup — a
supplier's general rule or individual override, and a store's general or individual markup.
Prices such as `55 900 ₽ + 3% = 57 577 ₽` and `55 500 ₽ + 3% = 57 165 ₽` must not stay odd
roubles; they end in a round retail figure.

## Decision

1. A price computed from a percentage markup above zero is rounded **up** to the nearest
   50 roubles — the next price ending in 00 or 50:
   `ceil(purchase × (1 + percent / 100) / 50) × 50`. Thus `57 577 → 57 600` and
   `57 165 → 57 200`; an exact multiple of 50 stays unchanged.
2. The rule applies to the supplier catalogue (all rules and per-product overrides), the
   store's general markup and the individual bulk/category markup, in the backend domain and
   in the frontend previews and exports.
3. A fixed markup keeps its existing whole-rouble rounding half up, and a zero percentage
   markup leaves the price unchanged (only rounding to a whole rouble as before).
4. The migration `f3a7c2d9e4b1` recomputes the derived catalogue `product_offers.sale_price`
   and `market_listings.sale_price` rows; explicit store retail prices are not rewritten.

## Consequences

- The supplier's listing and offer sale prices, margins, store retail prices, Telegram
  showcase and exports all agree on the same whole-rouble price ending in 00 or 50.
- The migration is reversible: its downgrade restores the previous half-up whole-rouble
  rounding of derived catalogue prices.
- Tests cover both owner examples, a price ending in 50, fixed markups and a zero markup in
  the catalog and inventory domains and both frontend markup modules.
