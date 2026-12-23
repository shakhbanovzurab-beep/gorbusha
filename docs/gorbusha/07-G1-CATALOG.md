# G1 — Catalog and pricing: package plan

- **Status:** in progress. G1.1 domain and tables are implemented; the import pipeline follows.
- **Source of truth:** [05-BACKEND_PLAN.md](05-BACKEND_PLAN.md) §G1, [03-ARCHITECTURE.md](03-ARCHITECTURE.md) §6.3
  and §7.2, [04-API_CONTRACTS.md](04-API_CONTRACTS.md) §4.
- **Rule:** one increment per session, each with domain, application, infrastructure, channel, tests, OpenAPI,
  generated client and docs. Gates run once per increment.

## Goal and boundaries

A supplier imports upstream vendors' price lists (XLSX/XLS/CSV), the catalogue merges the offers into one
product per `brand|normalized name`, markup rules produce a sale price, and the store market reads only the
sale price. Purchase prices, vendor names in a supplier's private catalogue and markup never leak to a store.

**Depends on:** G0. **Blocks:** G2, G5, G6.

**Slices:** `catalog` (new), `files` (upload purpose `price_list`), `billing` (limits, read-only port),
`analytics` (events).

## Tables (G1.1)

| Table | Key columns |
|---|---|
| `vendors` | id, account_id, name, normalized_name, unique (account_id, normalized_name) |
| `price_lists` | id, account_id, vendor_id, kind price/preorder/stock, file_name, file_key, file_size, comment, status processing/ready/failed, items_count, error_code, uploaded_at, processed_at |
| `price_list_imports` | id, account_id, price_list_id, status, stats jsonb, errors jsonb, started_at, finished_at |
| `catalog_products` | id, account_id, key, name, brand, storage, category, created_at, updated_at, unique (account_id, key) |
| `product_offers` | id, account_id, product_id, price_list_id, vendor_id, price numeric, place_kind, place_code, place_emoji, stock, sku, uploaded_at; indexes (account_id, product_id, price), (account_id, sku) |
| `markup_rules` | id, account_id, scope all/category/vendor/product, target, kind percent/fixed, value, active, priority |
| `markup_overrides` | account_id, product_id, kind, value, updated_at |
| `market_listings` | id, account_id, product_id, best_offer_id, purchase_price, sale_price, stock, sku, category, currency, updated_at, unique (account_id, product_id); indexes (category, sale_price), (sale_price), trigram on name/brand, (account_id) |
| `catalog_views` | id, account_id, user_id, name, filters jsonb, sort jsonb, system |
| `catalog_automation` | account_id PK, auto_update, schedule, recalc, new_items, notify, threshold, notify_new_vendors |
| `catalog_runs` | id, account_id, at, action, ok, detail |

All account tables use `AccountAccessPolicy` and row-level security on `org_id` until G0.2b renames it to
`account_id`. New catalog tables are written with the bridge column name `org_id`; the API exposes
`account_id`.

## Increments

1. **G1.1 — domain and tables (done).** Product key, category classifier, storage, offer place, markup
   precedence, price with markup, best offer, listing. Core tables, indexes, RLS, grants, migration. Saved
   views and automation land with G1.6–G1.7. Acceptance: domain tests; schema clean; tenant isolation.
2. **G1.2 — upload and import (implemented in the working tree).**
   `POST /v1/me/uploads` purpose `price_list`; `POST /v1/catalog/price-lists`; task
   `catalog.parse_price_list` on `bulk`; parsers `price/preorder/stock`; `python-calamine` for xlsx/xls,
   stdlib CSV; row validation, error report, atomic replace; `processing|ready|failed`. Besides a header
   table, the parser reads the three block shapes suppliers actually send: a product line followed by
   `18 Nov 🇮🇳 52050`; a product line followed by `SKU · date · 🇮🇳 IN · 52 360 · 35` rows; and one-line
   stock rows such as `14 512GB Blue 🇮🇳   54 850`. The brand comes from the sheet name or the product
   prefix, an iPhone model number gets its `iPhone` prefix, every offer keeps its country, and the cheapest
   in-stock offer names the listing. Country flags are stored as ISO codes and shown as Russian names
   (`JP` → «Япония»). Vendor create/list and price-list list/detail/replace/delete are live. The 50k-row p95
   benchmark is still to be run on the test host; corrupt files, duplicate rows and replacement are covered
   by tests.
3. **G1.3 — supplier catalogue reads (done).**
   `/v1/catalog/products` with filters, sorts and cursors; product detail with offers, price history, markup,
   purchase/sale/margin; totals and facets. The account predicate is in every query; a store cannot call the
   supplier routes. Acceptance: no N+1 (the best offer and offer count are joins/subqueries); keyset
   pagination; isolation.
4. **G1.4 — markup API (done).**
   Rules CRUD/toggle, overrides single/bulk/clear, resolution and recompute. A rule change schedules
   `catalog.recompute_listings` on `bulk`; overrides rebuild their product immediately; clear-all schedules
   the whole account. Acceptance: precedence tests; a rule change updates listings within one task; no negative
   price.
5. **G1.5 — market projection and reads (done).**
   `market_listings` materialized on import/markup change; `/v1/catalog/market` with sale price, stock and
   supplier profile; `/v1/catalog/market/facets`; `/v1/catalog/market/{product_id}`; keyset pagination. The
   store reads the `market_catalog` view, which exposes only sale fields and the supplier profile; purchase
   price and markup are not columns of the view. Acceptance: a store sees sale prices, never purchase/markup;
   a supplier cannot enter the market; isolation by view column set.
6. **G1.6a — read-only SQL (done) and G1.6b — saved views (done).**
   `POST /v1/catalog/query` runs one `SELECT`/`WITH` over the catalogue tables: the `products` view and the
   vendors, price lists, imports, products, aliases, offers, markup and listing tables, plus saved views,
   export jobs, automation settings/history and the catalogue-health projection. Joins, CTEs and
   aggregates work; writes, DDL, comments, system schemas and functions outside a closed list are refused
   ([ADR 0116](../adr/0116-sql-console-closed-function-list.md)). The
   statement runs in a read-only transaction, row-level security supplies the account predicate, the plan is
   checked for foreign relations, and the result is capped at 1 000 rows and 4 MB. A refusal is a readable 200 `error`,
   not a 500. Saved views are personal
   `catalog_views` rows with CRUD and account-data export/erasure. Server-side exports (CSV/XLSX/MD/PDF) and
   their storage jobs are in G1.6c. The member's saved views are also covered by the deletion registry.
7. **G1.6c — server-side exports (done for CSV/XLSX/MD).**
   `POST /v1/catalog/exports` queues `catalog.build_export`; the worker writes the file to S3 and
   `GET /v1/catalog/exports/{id}` returns the state and a signed link. Fields are name, brand, category,
   purchase, sale, margin, stock, supplier, offers count and update time; selected scope is capped at 500
   keys. PDF is refused as `export_format_unsupported` until a Unicode font is bundled; CSV/XLSX/MD are
   covered by tests and open correctly.
8. **G1.7a — automation settings, manual run and history (done).**
   `GET/PATCH /v1/catalog/automation`, `POST /v1/catalog/automation/run` and
   `GET /v1/catalog/automation/runs`. Settings live in `catalog_automation`; runs in `catalog_runs`. A manual
   run queues `catalog.recompute_listings` for the whole account and records the run; a repeat is safe because
   the rebuild is idempotent. Auto-update without a source is refused as `auto_update_unavailable` (GB-D10).
   Per-product price changes write `catalog.price.changed` in the same transaction as the listing; the event
   carries the old and new purchase/sale prices and the account/product ids.
9. **G1.8a — price-list upload and list on the API (done).**
   The supplier picks Excel/CSV files, the client asks `/v1/me/uploads` for a `price_list` object, PUTs the
   parts to S3, completes, creates or reuses a vendor, creates/replaces/deletes price lists and polls their
   status. `dev:api` is required for the price-list tab.
10. **G1.8b — catalogue and store market on the API (done).**
    `/v1/catalog/products` fills the supplier catalogue with markup, sale, margin, stock and the best offer;
    the best offer carries its `vendor_id` so supplier filters and vendor markup rules match. The store market
    reads `/v1/catalog/market`; the store sees only the sale price, stock and supplier profile.
11. **G1.8c — markup, SQL, saved views, exports and automation on the API (done).**
    Markup rules and per-product/bulk overrides use `/v1/catalog/markup-*`; the SQL console calls
    `POST /v1/catalog/query`; saved views use `/v1/catalog/views`; exports queue a server job and open its
    signed link; automation reads and writes `/v1/catalog/automation` and shows the run history. The browser
    no longer builds catalogue files, keeps demo rules/runs/views or parses SQL locally. PDF stays out of the
    form until a Unicode font is bundled.

## API surface

`/v1/catalog/price-lists*`, `/v1/catalog/vendors`, `/v1/catalog/products*`, `/v1/catalog/market*`,
`/v1/catalog/markup-rules*`, `/v1/catalog/products/overrides`, `/v1/catalog/products/{key}/override`,
`/v1/catalog/views*`, `/v1/catalog/query`,
`/v1/catalog/exports*`, `/v1/catalog/automation*`. Exact shapes are in
[04-API_CONTRACTS.md](04-API_CONTRACTS.md) §4.

## Tests

Parser fixtures for three file shapes, malformed files, duplicate rows, property-based price computation,
category table, markup precedence, listing recompute, market query plans, SQL table allowlist, RLS and
refusals, export, tenant isolation. Domain tests live in `backend/tests/features/catalog`.

## Deferred by design

- Auto-update without a source (GB-D10).
- Per-vendor column mapping profiles: the first version uses the `kind` strategy and header synonyms; a saved
  vendor profile is the next extension if real files need it.
- LLM review of imports: optional, after parsing, non-blocking and never writes prices. Not part of G1.
