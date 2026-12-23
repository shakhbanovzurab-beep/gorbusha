# analytics

What happened in the trade, already counted: the supplier's dashboard, the store's dashboard and the operator's view of the whole platform, read from a daily projection instead of from the orders themselves.

- Plan: [docs/gorbusha/12-G6-ANALYTICS.md](../../../../../docs/gorbusha/12-G6-ANALYTICS.md). Decisions: [ADR 0091](../../../../../docs/adr/0091-admin-dashboard-and-plans.md) (the operator's dashboard).
- Public surface: `contracts` (`analytics.projection.drift`, the fact that a projected day disagreed with its source) and `contracts/maintenance.py` (`ANALYTICS_MAINTENANCE`, a rebuild a command may ask for).
- Reads through ports: `ORDERS_ANALYTICS` and `INVENTORY_ANALYTICS`.

## Tables

`analytics_account_daily`, `analytics_order_funnel`, `analytics_catalog_health`, `analytics_ecosystem_daily` and `analytics_projection_state`. All are derived: dropping and rebuilding them loses nothing.

## How a day is counted

An order, price, price list or sale event only marks its business day (Europe/Moscow, [ADR 0058](../../../../../docs/adr/0058-time-zones-the-persons-and-the-business-zone.md)) as pending; the rebuild task does the work outside the delivery's transaction. A nightly job rebuilds the recent window, and the reconciler compares a projected day with its source, repairs a drift and reports it.

## Routes

`GET /v1/analytics/dashboard` (supplier), `GET /v1/analytics/store` (store), `GET /v1/admin/analytics/ecosystem` (operator).

## Leo

The `analytics` toolset reads the same projection, answers a question with one SQL query over the account's own rows and draws charts. `knowledge/` is the handbook Leo reads before writing SQL.
