# ADR 0091 — Operator dashboard and the simplified plan catalogue

- **Status:** accepted by the owner on 2026-12-09.
- **Context:** [admin dashboard metrics](../admin-dashboard-metrics.md), [03-ARCHITECTURE](../gorbusha/03-ARCHITECTURE.md).

## Decision

1. **The operator dashboard reads projected platform data.** The nightly ecosystem rebuild
   stores sales, people, Leo and storage aggregates in `analytics_ecosystem_daily.metrics`
   and every active account's period rows in the existing JSON lists. The API reads only
   platform tables, so the admin route never opens business tables under row-level security.
2. **The dashboard shows live money, Leo and storage blocks.** The API adds GMV, average
   order, store revenue and profit, refunds, cancellations, active accounts, people counts,
   Leo spend/tokens and storage thresholds, plus equal-window deltas and daily series for
   orders/GMV, store revenue/profit and Leo spend charts. Supplier and store tables are
   searchable, sortable and exportable as CSV.
3. **The plan editor keeps only name, slug, price and limits.** Audience, seats, custom
   pricing, capabilities, feature lines, ordering and visibility are no longer edited; the
   saved plan preserves those fields where they exist and starts new plans with product
   defaults.
4. **The Free plan is retired as a product.** Its row is archived, never listed in the admin
   catalogue and never offered on the pricing page. The row remains billing's internal
   fallback with a stable id so lapsed subscriptions keep deterministic limits; removing the
   fallback itself needs a separate decision.
5. **The promo-codes section leaves the admin cabinet.** Existing promo endpoints remain for
   checkout and the operator's Leo report; the cabinet no longer creates or edits codes.

## Consequences

- The dashboard's tables show accounts with activity in the chosen period; accounts without
  orders or sales are not invented by the projection.
- An archived fallback is visible only to billing code, not to an operator.
- The plan form can no longer create free or custom-priced plans; existing hidden fields are
  preserved on edit.
