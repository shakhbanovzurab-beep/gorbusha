# Analytics schema

This is the queryable part of the Gorbusha database for product analytics. Every table is
inside the current account's scope: row-level security already limits a supplier to orders
where it is the supplier and a store to orders, sales and listings that belong to it. Never
add an account filter from `app.*` functions: they are not part of the SQL subset.

The SQL tool accepts one `SELECT` or `WITH` statement, up to 4 000 characters and 1 000
rows. Use aggregation and a `LIMIT`; dates are business dates in `Europe/Moscow`
(`timestamptz` columns are stored with time zones). Do not use comments, quoted identifiers,
multiple statements or data-changing commands.

## Orders: the supplier's sales and the store's purchases

### `orders`

One purchase order between a store and one supplier. Orders hidden on the current account's
side (the store's or supplier's deletion marker) are already excluded by row-level security,
so `orders`, `order_items` and `order_events` match the account's visible order list.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `number` | text | Unique order number |
| `draft_id` | uuid, null | The draft it was sent from |
| `org_id` | uuid | The store account; indexed with status and created_at |
| `supplier_org_id` | uuid | The supplier account; indexed with status and created_at |
| `store_name`, `store_city`, `store_contact`, `store_phone` | text | Snapshot of the store at sending time |
| `supplier_name`, `supplier_city`, `supplier_contact`, `supplier_phone` | text | Snapshot of the supplier |
| `status` | text | `sent`, `processing`, `packed`, `shipped`, `delivered`, `cancelled` |
| `payment` | text | `pending`, `paid` |
| `delivery` | text | `pickup`, `courier`, `transport` |
| `comment` | text | Buyer's comment |
| `expected_at` | timestamptz, null | Expected delivery |
| `created_at` | timestamptz | When the order was sent; the analytics day |
| `updated_at` | timestamptz | Last change |

### `order_items`

One snapshotted line of an order. Historical money is here, not in the current catalogue.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `order_id` | uuid | FK → `orders.id`, `ON DELETE CASCADE`; indexed |
| `org_id` | uuid | Store account |
| `supplier_org_id` | uuid | Supplier account |
| `product_id` | uuid | Catalogue product id at sending time |
| `name` | text | Product name as snapshotted |
| `sku` | text, null | SKU as snapshotted |
| `quantity` | integer | 1–9999 |
| `price` | numeric(14,2) | Unit sale price to the store |
| `cost` | numeric(14,2) | Supplier's purchase price at sending time; 0 for old rows |
| `currency` | text | ISO 4217, normally `RUB` |
| `created_at` | timestamptz | Line creation |

`order_items.price * quantity` is the order line's money. `order_items.cost * quantity` is
the supplier's cost. The order's amount is the sum of its lines; do not read the current
`market_listings.sale_price` for a historical order.

### `order_events`

Status history, append-only. Use it for time-in-status and cancellation reasons.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `order_id` | uuid | FK → `orders.id` |
| `org_id`, `supplier_org_id` | uuid | Both sides of the order |
| `from_status` | text, null | Null at creation |
| `to_status` | text | New status |
| `actor_user_id` | uuid, null | Who changed it |
| `actor_side` | text | `store`, `supplier`, `system` |
| `note` | text | Reason or comment |
| `created_at` | timestamptz | When it changed |

### `order_drafts` and `order_draft_items`

Open baskets, not completed orders. `order_drafts.status` is `open`, `sending` or `split`;
`order_draft_items` holds the lines. Use them only for "what is being prepared", never for
revenue.

## Consumer sales: the store's revenue

### `sales`

One consumer sale of a store.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `org_id` | uuid | Store account; indexed with `occurred_at` |
| `number` | text | Unique sale number |
| `external_id` | text, null | Provider id |
| `channel` | text | `telegram`, `site`, `retail`, `api` |
| `status` | text | `paid`, `pending`, `refunded` |
| `customer` | text | Customer name or handle |
| `bot_username`, `manager` | text, null | Telegram bot / manager |
| `total` | numeric(14,2) | What the customer paid |
| `cost` | numeric(14,2) | Cost of goods |
| `margin` | numeric(14,2) | `total - cost` as recorded by sales |
| `occurred_at` | timestamptz | The sale moment; the analytics day |
| `created_at`, `updated_at` | timestamptz | Record times |

Only `status = 'paid'` is revenue. `pending` is not revenue yet; `refunded` is a return and
is reported separately, never netted into paid revenue.

### `sale_items`

One line of a consumer sale.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `sale_id` | uuid | FK → `sales.id`, `ON DELETE CASCADE` |
| `org_id` | uuid | Store account |
| `sku` | text | Product SKU, may be empty |
| `name` | text | Product name |
| `quantity` | integer | Units |
| `price` | numeric(14,2) | Unit sale price |
| `cost` | numeric(14,2) | Unit cost |
| `created_at` | timestamptz | Line creation |

## Catalogue: current products, offers and stock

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

The store's current market row for a product: the best offer, the sale price and the stock.
This is the current picture, not history; for historical sales use `order_items` or
`sale_items`.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | PK |
| `org_id` | uuid | Store account |
| `product_id` | uuid | FK → `catalog_products.id` |
| `best_offer_id` | uuid | The chosen `product_offers` row |
| `name`, `brand`, `category` | text | Product copy |
| `purchase_price` | numeric(14,2) | Best purchase price |
| `sale_price` | numeric(14,2) | Store's sale price |
| `stock` | integer, null | Units; null means unknown |
| `reserved_stock` | integer | Units held by sent orders |
| `sku` | text, null | Product SKU |
| `currency` | text | ISO 4217 |
| `updated_at` | timestamptz | Last rebuild |

### `products` (view)

A convenience view over `catalog_products`, `market_listings`, `product_offers` and
`vendors` with `security_invoker = true`. It exposes `name`, `brand`, `category`,
`best_price`, `best_supplier`, `country`, `offers_count`, `stock`, `markup`, `sale_price`,
`margin`, `updated_at`. It is current data only.

### `vendors` and `price_lists`

`vendors(id, org_id, name, normalized_name, created_at)` names an upstream vendor.
`price_lists(id, org_id, vendor_id, kind, file_name, file_key, file_size, comment, status,
items_count, error_code, uploaded_at, processed_at)` records one imported file; `kind` is
`price`, `preorder` or `stock`; `status` is `processing`, `ready` or `failed`. The latest
`processed_at` of a ready list is the catalogue's freshness.

## The reconciled daily projection

Use these tables for official dashboard totals and for day-by-day trends. They are rebuilt
from the source tables and reconciled every night; do not rebuild the same sum in a more
complicated way unless you need a dimension the projection does not keep.

### `analytics_account_daily`

One account's business day.

| Column | Type | Notes |
|---|---|---|
| `account_id` | uuid | PK part; the store or supplier account |
| `day` | date | PK part; business day in `Europe/Moscow` |
| `orders` | integer | Non-cancelled orders created that day |
| `draft_orders` | integer | Open drafts at the end of the day (store) |
| `revenue` | numeric(16,2) | Supplier: order revenue. Store: paid sales revenue |
| `purchases` | numeric(16,2) | Store: non-cancelled order value. Supplier: 0 |
| `average_order` | numeric(16,2) | Revenue (supplier) or purchases (store) / orders |
| `margin` | numeric(16,2) | Supplier: revenue − cost. Store: paid sales margin |
| `catalog_products` | integer | Current catalogue size (store market; supplier catalogue) |
| `out_of_stock` | integer | Products with stock = 0 |
| `fresh_at` | timestamptz, null | Last ready price list (supplier) |
| `status_counts` | jsonb | Current order counts by status |
| `top_stores` | jsonb | Supplier's top stores: `{id,name,orders,amount}` |
| `top_categories` | jsonb | Supplier's top categories: `{key,amount}` |
| `top_products` | jsonb | Supplier's top products: `{id,name,sku,quantity,amount}` |
| `top_suppliers` | jsonb | Store's top suppliers: `{id,name,orders,amount}` |
| `recent_orders` | jsonb | Store's latest orders: `{id,number,supplier,amount,status,created_at}` |
| `catalog_categories` | jsonb | Store market categories: `{key,count}` |
| `updated_at` | timestamptz | Rebuild time |

### `analytics_order_funnel`

One account's orders created on a business day, by their current status.

| Column | Type | Notes |
|---|---|---|
| `account_id` | uuid | PK part |
| `day` | date | PK part; the order's creation day |
| `status` | text | PK part; one of the six statuses |
| `count` | integer | Orders in that status |
| `amount` | numeric(16,2) | Their order value |

The funnel includes `cancelled`; the daily `orders`/`revenue` figures do not. `count` is a
snapshot at the last rebuild, so it can change when an old order changes status.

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

## Keys and relationships

- `orders 1 — N order_items` on `order_items.order_id = orders.id`.
- `orders 1 — N order_events` on `order_events.order_id = orders.id`.
- `sales 1 — N sale_items` on `sale_items.sale_id = sales.id`.
- `catalog_products 1 — N product_offers` on `product_offers.product_id`.
- `catalog_products 1 — N market_listings` on `market_listings.product_id`.
- `vendors 1 — N price_lists` and `vendors 1 — N product_offers`.
- `market_listings.best_offer_id → product_offers.id` (the selected offer).
- `analytics_account_daily`, `analytics_order_funnel` and `analytics_catalog_health` share
  `(account_id, day)`; the first is one row per account-day, the funnel adds `status`.

All account-owned rows carry `org_id` (orders, items, sales) or `account_id` (projection).
The database's row-level security filters them; do not join identity, billing, files,
meetings or other personal slices, which are outside this analytics schema.
