# Analytics schema: common tables

The account side in the header names the tables this account may query: a store reads its
own assortment and the public supplier market views, a supplier reads its catalogue and
listings. Row-level security already limits every table to the current account: never add
an account filter from `app.*` functions, they are not part of the SQL subset. Tables of
the other side of the market are outside this schema: under RLS they return no rows (and
the SQL tool refuses store tables for a supplier); never query them.

The SQL tool accepts one `SELECT` or `WITH` statement, up to 4 000 characters and 200 rows
per result (use aggregation and a `LIMIT`; a longer result is truncated). Dates are business
dates in `Europe/Moscow` (`timestamptz` columns are stored with time zones). Do not use
comments, quoted identifiers, multiple statements or data-changing commands.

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
| `cost` | numeric(14,2) | Supplier's purchase price at sending time; 0 for old rows. Only a supplier has this column: for a store it does not exist |
| `currency` | text | ISO 4217, normally `RUB` |
| `created_at` | timestamptz | Line creation |

`order_items.price * quantity` is the order line's money. `order_items.cost * quantity` is
the supplier's cost, which only the supplier can query. The order's amount is the sum of its lines; do not read a current
listing's `sale_price` for a historical order.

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

One consumer sale of a store. A supplier has no rows here; the store's revenue is below.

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

## The reconciled daily projection

Use these tables for official dashboard totals and for day-by-day trends. They are rebuilt
from the source tables and reconciled every night; do not rebuild the same sum in a more
complicated way unless you need a dimension the projection does not keep.

### `analytics_account_daily`

One account's business day, in the current account's scope.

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
| `catalog_products` | integer | Store: active listings in `market_catalog` across all suppliers (the public store market), not the store's own `store_products`. Supplier: products in its own catalogue |
| `out_of_stock` | integer | Products with `stock = 0` in that same catalogue |
| `fresh_at` | timestamptz, null | Last ready price list (supplier) |
| `status_counts` | jsonb | Current order counts by status |
| `top_stores` | jsonb | Supplier's top stores: `{id,name,orders,amount}` |
| `top_categories` | jsonb | Supplier's top categories: `{key,amount}` |
| `top_products` | jsonb | Top products: `{id,name,sku,quantity,amount}` |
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
snapshot at the last rebuild, so it can change when an old order or sale changes status.

## Common keys and relationships

- `orders 1 — N order_items` on `order_items.order_id = orders.id`.
- `orders 1 — N order_events` on `order_events.order_id = orders.id`.
- `sales 1 — N sale_items` on `sale_items.sale_id = sales.id`.
- `analytics_account_daily` and `analytics_order_funnel` share `(account_id, day)`.

The database's row-level security filters account-owned rows; do not join identity, billing,
files, meetings or other personal slices, which are outside this analytics schema.
