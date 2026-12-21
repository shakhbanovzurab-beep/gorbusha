## Supplier catalogue and market

A supplier's own catalogue is `catalog_products` with `product_offers`,
`market_listings` and the `products` view. These tables belong to the supplier account and
are not available to a store. Do not query `store_products`, `store_markups`,
`market_catalog` or `market_offers`: they are not part of a supplier's schema and the SQL
tool refuses them for a supplier.

### `catalog_products`

A supplier's canonical product (one per brand and normalized name).

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `org_id` | uuid | Supplier account |
| `key` | text | Stable key, unique inside the account |
| `name` | text | Product name |
| `brand` | text | Brand |
| `category` | text | Category key |
| `storage`, `color` | text, null | Variant attributes |
| `preferred_price_list_id` | uuid, null | Preferred price list |
| `created_at`, `updated_at` | timestamptz | Record times |

### `product_offers`

A supplier's vendor price for a product from one price list. This is the supplier's private
purchase side; stores do not read this table.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `org_id` | uuid | Supplier account |
| `product_id` | uuid | FK → `catalog_products.id` |
| `price_list_id` | uuid | FK → `price_lists.id` |
| `vendor_id` | uuid | The upstream vendor |
| `price` | numeric(14,2) | Purchase price |
| `sale_price` | numeric(14,2) | Supplier's sale price to stores after markup |
| `currency` | text | ISO 4217 |
| `price_date` | date, null | Date on the price list |
| `in_stock` | boolean, null | Vendor's flag |
| `stock` | integer, null | Units; null means unknown |
| `sku` | text, null | Vendor SKU |
| `place_kind` | text, null | `country` or `category` |
| `place_code`, `place_emoji` | text, null | Place value |
| `source_name`, `source_sheet`, `source_row`, `raw_line` | mixed | Import provenance |
| `match_method`, `match_confidence` | mixed | Matcher provenance |
| `uploaded_at` | timestamptz | Import time |

### `market_listings`

The supplier's current market row for a product: the chosen best offer, the supplier's
purchase price and its sale price to stores, and the stock. This is a supplier-owned table,
not a store table; a store reads the public `market_catalog` view instead. It is the current
picture, not history; for historical sales use `order_items` or `sale_items`.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `org_id` | uuid | Supplier account |
| `product_id` | uuid | FK → `catalog_products.id` |
| `best_offer_id` | uuid | The chosen `product_offers` row |
| `name`, `brand`, `category` | text | Product copy |
| `purchase_price` | numeric(14,2) | Supplier's purchase price of the best offer |
| `sale_price` | numeric(14,2) | Supplier's sale price to stores |
| `stock` | integer, null | Units; null means unknown |
| `reserved_stock` | integer | Units held by sent orders |
| `sku` | text, null | Product SKU |
| `currency` | text | ISO 4217 |
| `updated_at` | timestamptz | Last rebuild |

`market_listings` has no `markup` or `margin` columns: compute
`(sale_price - purchase_price) / nullif(purchase_price, 0) * 100` and
`sale_price - purchase_price` when needed.

### `products` (view)

A convenience view over `catalog_products`, `market_listings`, `product_offers` and
`vendors` with `security_invoker = true`. It exists for supplier accounts and exposes only
their own listings: `name`, `brand`, `category`, `best_price`, `best_supplier`, `country`,
`offers_count`, `stock`, `markup`, `sale_price`, `margin`, `updated_at`. A store cannot read
it (the SQL tool refuses it there). It is current data only.

### `vendors` and `price_lists`

`vendors(id, org_id, name, normalized_name, created_at)` names an upstream vendor.
`price_lists(id, org_id, vendor_id, kind, file_name, file_key, file_size, comment, status,
items_count, error_code, uploaded_at, processed_at)` records one imported file; `kind` is
`price`, `preorder` or `stock`; `status` is `processing`, `ready` or `failed`. The latest
`processed_at` of a ready list is the catalogue's freshness.

### `analytics_catalog_health`

One supplier's catalogue at the end of a business day.

| Column | Type | Notes |
|---|---|---|
| `account_id` | uuid | PK part |
| `day` | date | PK part |
| `products` | integer | Products in the catalogue |
| `in_stock` | integer | `stock > 0` |
| `out_of_stock` | integer | `stock = 0` |
| `no_stock` | integer | `stock IS NULL` |
| `last_import_at` | timestamptz, null | Last ready price list |

### Supplier keys and relationships

- `catalog_products 1 — N product_offers` on `product_offers.product_id`.
- `catalog_products 1 — N market_listings` on `market_listings.product_id`.
- `vendors 1 — N price_lists` and `vendors 1 — N product_offers`.
- `market_listings.best_offer_id → product_offers.id` (the selected offer).
- `analytics_catalog_health` uses `(account_id, day)`.
