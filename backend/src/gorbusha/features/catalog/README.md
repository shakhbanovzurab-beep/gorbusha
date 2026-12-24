# catalog

The supplier catalogue and the store market (G1). A supplier imports upstream vendors' price lists, the
catalogue merges the offers into one product per `brand|normalized name`, markup rules produce a sale price,
and the store market reads only the sale price.

## G1.1 — domain and tables

Implemented in `domain/`:

- `products.py` — `product_key(brand, name)`, `normalized_name`, `storage_of`;
- `categories.py` — the classifier from the owner's price lists;
- `places.py` — a country code or a supplier's category chip, flag/emoji keys;
- `markup.py` — override, product, category, vendor and all rules; percent/fixed; a percent
  sale price rounds up to 50 roubles (00 or 50), a fixed sum rounds half up to a whole rouble;
- `listings.py` — the cheapest in-stock offer, the listing's purchase, sale, stock and update time.

Tables in `infrastructure/records.py`: `vendors`, `price_lists`, `price_list_imports`, `catalog_products`,
`product_offers`, `markup_rules`, `markup_overrides`, `market_listings`. Every table carries company isolation;
the migration is `2026_11_22_bcb26b4b0ac8_catalog_tables.py`. Saved views, automation and runs land with
G1.6–G1.7, when their endpoints exist.

Tests: `backend/tests/features/catalog/test_domain.py` and `test_tables.py`.

## Next

- G1.6c follow-up — PDF export with a bundled Unicode font;
- G2 — orders and drafts build on the catalogue rows and market offers.

Every price list — a supplier's and a store's — is read by one intake (`application/price_intake`,
published as `PRICE_LIST_READER`, ADR 0096): spreadsheets, CSV and text, HTML tables, PDF and Word.
The code reads header tables and the block shapes real suppliers send; the model of the
`price_import` role (Admin > AI models) maps unclear columns and reads what the code could not,
through `CoreServices.ai`, zero-retention endpoints only. Countries are stored as ISO codes and
rendered as Russian names in the cabinet; dollars and euros are kept in roubles at the central
bank's rate.

G1.1–G1.5, G1.6a–c, G1.7a–b and G1.8a–c are in place: tables, import, supplier catalogue reads, markup
with recompute, the safe store market view, a grammar-only catalogue query, personal saved views,
CSV/XLSX/MD export jobs, manual recalculation settings with run history, price-change events, and every
supplier catalogue screen on the API.

The package plan is [docs/gorbusha/07-G1-CATALOG.md](../../../../../docs/gorbusha/07-G1-CATALOG.md).

Purchase prices and markup never leave the supplier's catalogue; the market endpoint selects only sale
prices, stock and the supplier profile.

## Bulk catalogue (ADR 0089)

`GET /api/v2/catalog/bulk` and `GET /api/v2/catalog/market/bulk` return the whole view
in one gzipped body. The body is prepared from one `REPEATABLE READ` transaction and kept
in the LRU cache under `catalog.bulk.v4`, with a version, generation time and a fingerprint
of PostgreSQL in a header line. Every read checks the fingerprint; a mismatch, a miss or
a cache outage rebuilds from PostgreSQL, and the response reports `cache` or `database`.
A single `SET` switches the complete version atomically. The price-list parse task
rebuilds both snapshots after a committed import; a rebuild failure never fails the
import. The page endpoints stay for filtered and paginated reads.

The supplier read joins listings in one statement and reads every offer in another, so nothing
is counted by a subquery per product; the market read selects `market_catalog_bulk`, which omits the page
view's two per-row counts and has them folded once. Both set `enable_nestloop = off` for
the bulk transaction. The cabinet loads the bulk endpoint first and falls back to the page
loop if the deployment does not serve it; the tables render through `@tanstack/react-virtual`.

## Positions (ADR 0130)

A supplier's screen, its export and its dashboard count positions: one line per offer, as the price
list is written. The bulk body gives every product with all its `offers`; the cabinet turns each into
a line. One name with several SKUs in one country is several products: the first keeps the plain key,
the key of each other one ends with `|#<sku>` (`domain/products.py`), so prices and stock never mix.
`application/catalog_index.py` finds an article by its SKU before its name. A row that repeats a SKU
or a nameless duplicate is counted as skipped and named in the import's errors (`duplicate_sku`,
`duplicate_product`).

## Goods for on-demand sales (ADR 0125)

`MARKET_SUPPLY` gives the inventory slice every rouble listing of an active supplier, keyed by the same good:
brand, model, memory, colour and country. Each country of a listing is a row with its own price and stock.
`MarketSupplyReader` reads the view `market_supply` again only when
its fingerprint changes. `country_stock.py` quotes, holds and delivers the units of a named country for
`MARKET_STOCK`; `market_listings.reserved_countries` keeps what orders hold by country, and the rest of
`reserved_stock` belongs to the country of the best offer.

## What a name says (ADR 0128)

`domain/traits.py` reads a product's name and a store's category name into one shape: type, brand, words,
numbers, memory, country and what an accessory is for. Types come from `product_types.py` (model lines) and
`type_words.py` (words in the platform's 16 languages). A supplier's own group decides the type when the name
is uncertain. `MARKET_SUPPLY` gives these traits with every good.

`catalog_supplier_groups` keeps each supplier's groups by the id of their source: a price list's category
column, or a 1C group with its whole path. `infrastructure/price_intake/commerceml.py` reads a 1C export in
CommerceML 2, one XML or a ZIP with `import.xml` and `offers.xml`.
