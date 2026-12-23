# Metric definitions and accounting rules

These are the definitions the dashboards use. When a question asks for a dashboard number,
prefer the reconciled `analytics_*` tables; use `orders`, `order_items`, `sales` and
`sale_items` to explain it or to add a dimension the projection does not keep.

## Time

- A business day starts and ends in the platform's business time zone, `Europe/Moscow`.
- `timestamptz` columns are points in time; a day is
  `(column AT TIME ZONE 'Europe/Moscow')::date`, and a window is
  `column >= start_day::timestamp AT TIME ZONE 'Europe/Moscow' AND
  column < (end_day + 1)::timestamp AT TIME ZONE 'Europe/Moscow'`. A bare `::timestamptz` is
  midnight UTC, three hours into the business day: never use it for a window.
- A window and its comparison window have the same number of business days. The previous
  window ends the day before the current one starts.
- `analytics_account_daily.day` and `analytics_order_funnel.day` are already business days.
- A month means 30 days unless the person explicitly asks for a calendar month. State the
  exact range in the answer when it matters.

## Orders: supplier revenue and store purchases

An order is created when the store sends it. Its amount is frozen in `order_items`:

```
order_amount = sum(order_items.price * order_items.quantity)
order_cost   = sum(order_items.cost  * order_items.quantity)   -- a supplier's query only
```

`order_items.price` is the price the store pays; `order_items.cost` is the supplier's
purchase cost at that moment, a column a store's query does not have. Never use today's
catalogue price for a historical order.

### Net orders and gross statuses

- `net_orders` — orders created in the window whose status is **not** `cancelled`.
- `gross_orders` — every order created in the window, including cancelled.
- `cancelled_orders` — orders created in the window whose current status is `cancelled`.
- `cancellation_rate = cancelled_orders / nullif(gross_orders, 0)`.
- `orders` in `analytics_account_daily` is `net_orders`; `analytics_order_funnel.count`
  keeps the gross status split.
- The six statuses are `sent`, `processing`, `packed`, `shipped`, `delivered`, `cancelled`.
  They are current statuses, not a strict history: use `order_events` for transitions.

### Revenue and margin (supplier)

For a supplier, orders are sales to stores:

```
supplier_revenue = sum(order_amount) over net_orders in the window
supplier_cost    = sum(order_cost)   over net_orders in the window
supplier_margin  = supplier_revenue - supplier_cost
supplier_margin_percent = supplier_margin / nullif(supplier_revenue, 0) * 100
```

- A `cancelled` order contributes nothing to revenue, cost, margin, units or `net_orders`.
- A `delivered` order contributes even when `payment = 'pending'`; delivery marks it paid,
  but the order's value is earned by the supplier when it is not cancelled. Say so if the
  question is about cash collection rather than revenue.
- `average_order_value = supplier_revenue / nullif(net_orders, 0)`.
- `units = sum(order_items.quantity)` over net orders.
- `top_products` is by `sum(price * quantity)` over net orders, ties by name; each row has
  units and revenue.
- `top_categories` joins `catalog_products` on `product_id`; if a product is gone, use
  `'accessories'` as the projection does.
- `top_stores` is by revenue over net orders; each row has orders and revenue.

### Purchases (store)

For a store, the same order lines are what it bought:

```
store_purchases = sum(order_amount) over net orders in the window
store_order_cost = store_purchases
store_average_purchase = store_purchases / nullif(net_orders, 0)
```

Do not call `store_purchases` revenue: the store's revenue is consumer sales below.
`analytics_account_daily.purchases` and `.orders` are these figures.

### Order status meanings

| Status | Meaning | Counts in net orders / revenue |
|---|---|---|
| `sent` | Sent to the supplier | Yes |
| `processing` | Supplier accepted / preparing | Yes |
| `packed` | Packed | Yes |
| `shipped` | On its way | Yes |
| `delivered` | Delivered | Yes |
| `cancelled` | Cancelled by either side | No |

The funnel's `amount` is the order value in the status at the last rebuild. A cancelled
order keeps its historical amount in the funnel for diagnosis, but is excluded from revenue.
Cancellation reasons live in `order_events.note` where the actor left one.

### Drafts

`order_drafts` with `status = 'open'` are baskets, not orders. They do not enter orders,
revenue or purchases. `analytics_account_daily.draft_orders` is the count at the end of the
day. Use drafts for "what is waiting", never for sales.

## Consumer sales: store revenue, refunds and margin

A sale is a store's sale to its own customer. Only `status = 'paid'` is revenue.

```
sales_revenue = sum(sales.total)  where status = 'paid'   and occurred_at in the window
sales_cost    = sum(sales.cost)   where status = 'paid'   and occurred_at in the window
sales_margin  = sum(sales.margin) where status = 'paid'   and occurred_at in the window
paid_sales    = count(*)          where status = 'paid'   and occurred_at in the window
average_check = sales_revenue / nullif(paid_sales, 0)
```

- `pending` sales are not revenue yet; report them separately as "waiting".
- `refunded` sales are returns. Report `refunded_sales` and `refunded_amount =
  sum(total)` separately. Do not subtract a refund from the paid revenue of the same window
  unless the person explicitly asks for a net figure; if you do, show both numbers and say
  which one is net.
- `refund_rate = refunded_sales / nullif(paid_sales + refunded_sales, 0)`. Do not divide by
  all sales including pending unless you state that choice.
- `sales_margin_percent = sales_margin / nullif(sales_revenue, 0) * 100`.
- `sales.total` and `sales.cost` are the recorded totals; `sales.margin` is recorded by the
  sales slice. If you recompute `total - cost`, it must equal the recorded margin; when it
  does not, trust the recorded columns and say the source disagrees.
- `sales.channel` is `telegram`, `site`, `retail` or `api`; channel revenue is paid sales
  grouped by channel.
- `sale_items` is the product dimension of consumer demand: join to `sales` and keep only
  `status = 'paid'`. Revenue by product is `sum(sale_items.price * quantity)`, units is
  `sum(quantity)`, cost is `sum(sale_items.cost * quantity)`.

A store has both `purchases` (orders to suppliers) and `revenue` (paid sales). They are
different flows; never add or subtract them to make one "revenue".

## Catalogue, assortment and stock

- A supplier's catalogue is `catalog_products` with one `market_listings` row per product.
  `market_listings` is the supplier's own current market row with its purchase price
  (`purchase_price`) and its sale price to stores (`sale_price`); it is not a store table.
  The `products` view is the supplier's convenience view over its own catalogue.
- A store's own assortment is `store_products` (manual goods and settings for bought goods)
  with the global markup rule in `store_markups`. A store's public supplier market is
  `market_catalog` (one row per supplier listing with the supplier's sale price and stock)
  and `market_offers` (one row per supplier offer). A store must never query
  `market_listings`, `catalog_products`, `product_offers`, `products`, `vendors` or
  `price_lists`: they return no rows for a store and the SQL tool refuses them.
- `analytics_account_daily.catalog_products` for a store counts active `market_catalog`
  listings across all suppliers (the public store market), not the store's own assortment.
  For "my goods" count `store_products` with `manual = true AND hidden_at IS NULL` or use
  `inventory.products`.
- `in_stock` — `stock > 0`.
- `out_of_stock` — `stock = 0`.
- `no_stock` — `stock IS NULL` (unknown, not zero). Keep it separate from `out_of_stock`:
  `analytics_catalog_health` does, and the dashboards' `out_of_stock` is only zero.
- `fresh_at` — the latest `price_lists.processed_at` of a `ready` list for a supplier.
  `import_age_hours = (now() - fresh_at) / 3600` when it is not null.
- Supplier side: `market_listings` has no `markup` or `margin` columns. When needed compute
  `markup = (sale_price - purchase_price) / nullif(purchase_price, 0) * 100` and unit
  `margin = sale_price - purchase_price`; the `products` view exposes both for suppliers.
  A unit margin is not a period margin; do not sum it across sales without units sold.
- Store side: `store_products.retail_price` is an explicit retail price; when it is NULL the
  global `store_markups` rule applies to `purchase_price` (percent or fixed roubles). A NULL
  `retail_price` is not zero. `inventory.products` returns the exact computed retail price
  and final stock with the application's rounding; SQL analysis of raw `stock_adjustment`
  must say it is a base/correction, not final stock after paid sales.
- `reserved_stock` is held by sent orders; `available = stock - reserved_stock` where stock
  is not null. The projection does not keep `available`; compute it for a current-stock
  question and say it is current.

## Growth, comparisons and anomalies

- `delta_percent = (current - previous) / nullif(previous, 0) * 100`. When the previous
  value is zero, return null, not a fabricated percentage; say the base is zero.
- Always compare equal-length windows that end on the same weekday when possible. A 30-day
  window against the previous 30 days is the default.
- A simple anomaly rule for a daily series:
  - `z = (value - avg) / nullif(stddev_pop, 0)`;
  - flag `abs(z) >= 2` as an anomaly;
  - with fewer than 7 points, do not call anything an anomaly from z; say the history is too
    short and show the range instead.
- A practical change flag is `abs(delta_percent) >= 20` with both windows non-zero; show the
  actual values and the window lengths. Do not present a percentage alone.
- Check the denominator: a jump in average order value caused by one large order is not the
  same as broad growth. Show order count, units and average together.
- A status shift (for example `cancelled` rising) can lower revenue without a fall in demand;
  report the funnel alongside revenue.

## Charts and dashboards

- Choose the chart by the question, not by the data's shape:
  - **line** or **area** for a trend over time (days, weeks, months), with a continuous x axis;
  - **bar** for a comparison between categories, products, stores or channels;
  - **stacked_bar** for a composition whose parts add up to a whole;
  - **scatter** or **bubble** for a relationship between two numbers (bubble adds size);
  - **pie** or **treemap** for parts of a whole, when there are few categories;
  - **histogram** for frequencies, **box** or **violin** for distributions;
  - **heatmap** for a matrix of values, **correlation** for a correlation matrix;
  - **waterfall** for a change made of steps, **funnel** for stages of a process;
  - **sankey** for flows between stages, **radar** for a profile of several measures;
  - **candlestick** for prices with open/high/low/close, **gantt** for a schedule, and
    **contour** for a surface over x and y;
  - a **table** (no chart) for one row, many columns or exact values that are the point.
- For an uploaded CSV or spreadsheet, read it with `files.read` and draw its table with
  `analytics.chart`; `analytics.query` is only for the account's database.
- For a period trend, return every day of the period, including zero days. Join a generated
  calendar to the projection; do not let a gap or a short source table silently shorten the
  axis. The examples show the calendar pattern.
- Use at most one chart per answer. A second chart of the same numbers, or a chart plus a
  table that repeats every row, makes the answer longer without adding a finding.
- Give the chart a title that states the question, and label series in the answer's language.
  Keep numbers in the answer's locale; the cabinet formats them.
- For a price or assortment question, return a category/date column and numeric columns
  (purchase price, retail price, supplier sale price, margin, count) and pass `chart` in the
  same `analytics.query` call; a single number is a table, not a chart.
- The `analytics.query` result says `chart_drawn: true` when a chart artifact was produced;
  say the chart is ready and describe what it shows. If `chart_error` is not null, say why
  the chart was not drawn; never claim a chart is missing when `chart_drawn` is true.
- Put the insight in the text, not only in the chart: say what grew, fell, led or changed,
  with the values and the comparison window. The chart illustrates; the text makes the claim.
- A one-day period, a single order or fewer than two points is a number or a table, not a
  line. Do not draw a chart that cannot show a pattern.

## Queries and presentation

- `examples.sql` is a collection of separate query blocks, not one script. Send one block
  per `analytics.query` call; the SQL tool accepts exactly one `SELECT`/`WITH` statement.
- Aggregate in SQL; return at most 100 rows for a chart and 200 rows per query (a longer
  result is truncated). Use `LIMIT` and `ORDER BY`.
- Use `analytics_account_daily` for daily trend questions; it already applies the rules
  above and is reconciled. Use raw tables for product, supplier, store, status or event
  drill-downs.
- Give every money figure its currency (normally RUB). Do not sum different currencies; if
  a result has more than one, group by currency and say so.
- Round money to 2 decimals, percentages to 1 decimal, and keep the unrounded value for the
  next calculation. `nullif` the denominator and return null rather than zero when there is
  no data.
- When a number is missing because the projection has no row, say "no data for the period";
  do not report 0 unless the count is genuinely zero.
- Cite the source table or the tool result in the answer's wording; the chart is an
  illustration, the numbers are the claim.
- Do not paste SQL into the answer. The person asked for the finding, not the query; show
  the query only when they explicitly ask for it.
