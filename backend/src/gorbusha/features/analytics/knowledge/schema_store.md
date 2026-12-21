## Store assortment, prices and the supplier market

A store has two kinds of catalogue data: its own assortment in `store_products` (the goods
it sells, with its purchase and retail prices) and the public supplier market in
`market_catalog` and `market_offers` (what suppliers offer for sale). Use these tables for
"my prices", margins and supplier comparisons. Do not query `market_listings`,
`catalog_products`, `product_offers`, `products`, `vendors`, `price_lists` or
`analytics_catalog_health`: they belong to suppliers and return no rows for a store under
row-level security.

### `store_products`

The store's own assortment and its settings for bought goods. One row is either a manual
item (`product_id IS NULL`, `manual = true`, SKU and name set) or the store's settings for a
bought product (`product_id` set, `manual = false`).

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `org_id` | uuid | Store account |
| `product_id` | uuid, null | Bought product id; null for a manual item |
| `sku` | text, null | SKU, unique inside the store when set |
| `name` | text, null | Product name |
| `category` | text | Store category name; empty string when uncategorized |
| `memory`, `color`, `country` | text | Variant attributes; empty when unknown |
| `supplier_name` | text, null | Supplier name entered on a manual item; empty for an imported one |
| `purchase_price` | numeric(14,2), null | Store's purchase price (cost); null when unknown |
| `retail_price` | numeric(14,2), null | Explicit retail price; null means the global `store_markups` rule applies |
| `stock_adjustment` | integer | Base stock or stock correction stored for the item |
| `manual` | boolean | True for a manual/imported item, false for a bought product's settings |
| `hidden_at` | timestamptz, null | When the store hid the item; visible items have `hidden_at IS NULL` |
| `created_at`, `updated_at` | timestamptz | Record times |

Notes:

- Visible manual goods are `manual = true AND hidden_at IS NULL`. Bought goods appear in the
  assortment after a delivered order; their `store_products` row holds only settings.
- `retail_price` NULL is not zero: it means the store's global markup applies to
  `purchase_price`. Join `store_markups` for the rule. The `inventory.products` tool returns
  the exact computed retail price and final stock with the application's rounding; SQL
  analysis of the stored prices should say when a retail price is derived.
- `stock_adjustment` is not always the final stock: for a manual item the final stock is
  `max(0, stock_adjustment - paid quantity from sale_items matching the SKU)`, and for a
  bought product it adds delivered quantity and subtracts paid quantity. Use
  `inventory.products` for exact current stock, or compute with `sale_items` and delivered
  order lines and state the formula.
- `store_products` includes `hidden_at` rows; always filter `hidden_at IS NULL` for the
  current assortment.

### `store_markups`

The store's global markup over purchase prices for goods without an explicit `retail_price`.
One row per store; absent when no markup is set.

| Column | Type | Notes |
|---|---|---|
| `org_id` | uuid | PK; store account |
| `kind` | text | `percent` or `fixed` |
| `value` | numeric(14,2) | Non-negative markup: percent of purchase or fixed roubles |
| `updated_at` | timestamptz | Last change |

### `market_catalog` (view)

The public store market: one row per active supplier listing for a product. It exposes the
supplier's sale price to stores and stock, never the supplier's purchase cost, markup or
upstream vendor.

| Column | Type | Notes |
|---|---|---|
| `listing_id` | uuid | PK of the supplier market row |
| `catalog_product_id` | uuid | Supplier's catalogue product id |
| `product_key` | text | Stable product key |
| `name`, `brand`, `category` | text | Product copy |
| `storage` | text, null | Variant storage |
| `sale_price` | numeric(14,2) | Supplier's sale price to stores |
| `stock` | integer, null | Units; null means unknown |
| `currency` | text | ISO 4217, normally `RUB` |
| `sku` | text, null | Supplier SKU |
| `updated_at` | timestamptz | Listing rebuild time |
| `supplier_id` | uuid | Supplier account |
| `supplier_name`, `supplier_city`, `supplier_status` | text | Supplier profile |
| `supplier_rating` | numeric, null | Supplier rating |
| `supplier_contact_name`, `supplier_phone`, `supplier_telegram_username` | text | Public contact card |
| `min_order` | integer, null | Supplier minimum order |
| `offers_count` | bigint | Offers of this product in this supplier |
| `supplier_count` | bigint | Active suppliers of the same product key |
| `country_preferences`, `color` | jsonb/text | Product attributes kept by the catalogue |

### `market_offers` (view)

One public offer row of a supplier product from one price list. It exposes only the sale
price and stock, never the vendor or purchase cost.

| Column | Type | Notes |
|---|---|---|
| `offer_id` | uuid | Offer id |
| `supplier_id` | uuid | Supplier account |
| `catalog_product_id` | uuid | Supplier's catalogue product id |
| `price` | numeric(14,2) | Sale price to stores |
| `stock` | integer, null | Units; null means unknown |
| `sku` | text, null | SKU |
| `place_kind`, `place_code`, `place_emoji` | text, null | Vendor place tag (`country` or `category`) |
| `uploaded_at` | timestamptz | Import time |
| `price_list_id` | uuid | Price list the offer came from |

### Store keys and relationships

- `market_catalog.catalog_product_id` and `market_offers.catalog_product_id` both name the
  supplier's product; join `market_offers` to `market_catalog` on `catalog_product_id` and
  `supplier_id` when you need both levels.
- Compare `store_products` with `market_catalog` by normalized SKU:
  `lower(trim(m.sku)) = lower(trim(s.sku))`. The same product may have several supplier
  listings; group by supplier or take `min(sale_price)` as the best supplier offer.
- When you aggregate `market_catalog` in a subquery, select every column you use outside
  (for example `supplier_name` or `supplier_id`); a column absent from a subquery's SELECT
  list does not exist for the outer query.
- `store_products.purchase_price` is what the store recorded as its cost; compare it with
  `market_catalog.sale_price` (the supplier's current price to a store) only as a benchmark,
  not as a historical order price.
