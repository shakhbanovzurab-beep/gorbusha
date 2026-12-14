# ADR 0097 — Identical products are matched by every characteristic

- **Status:** accepted by the owner on 2026-12-12 ("offers of other suppliers only for identical
  products with a full match of characteristics: model, colour, memory, country").
- **Context documents:** [ADR 0096](0096-one-price-intake-with-a-model.md); catalogue README.

## Context

A store's «Все предложения» and «Пересечения» grouped offers by the product key
`brand|normalized name`. Suppliers write one product differently («Apple iPhone 16 128GB Черный
(EAC)», «iPhone 16 128Gb Black»), so identical goods never met, while «Все предложения» mixed the
product's offers from every country. The market views did not carry the colour at all, so the
store's «Цвет» column was always empty.

## Decision

1. `catalog/domain/sameness.py` builds a **sameness key** from the characteristics a name and the
   supplier's columns carry: brand, model words (order-free, without certification marks such as
   EAC or Ростест), memory, RAM (`12/256` with or without units) and colour (Russian colour names
   and synonyms in one spelling; shades such as «Deep Blue» are not «Blue»). Any differing
   characteristic gives a different key.
2. The country is compared offer by offer: «Все предложения» lists the offers of the same sameness
   key **and** the same country; «Пересечения» groups by the same pair, one best price per supplier,
   sorted by the saving.
3. Both market views gain the product's `color` (appended, revision `abe7da85cae5`); the market API
   rows carry `color` and `sameness`. The import keeps the supplier's colour column on a new product.
4. The bulk snapshot lives 24 hours instead of 15 minutes: every read already checks the data's
   fingerprint, so the time limit only made the next open rebuild a current snapshot. The cabinet
   loads the catalogue in the background when a panel opens and keeps it for the next opening.

## Consequences

- Two offers meet only when every characteristic agrees; a name without a colour meets only names
  without one.
- The key is computed when the market is read (about 2 000 rows in tens of milliseconds); no column
  to backfill.
