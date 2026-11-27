WITH bounds AS (
  SELECT date_trunc('day', now() AT TIME ZONE 'Europe/Moscow')::date AS today
),
days AS (
  SELECT (today - 29 + day_offset)::date AS day
  FROM bounds, generate_series(0, 29) AS day_offset
)
SELECT d.day::text AS day,
       COALESCE(SUM(oi.price * oi.quantity), 0)::numeric(16, 2) AS revenue,
       COUNT(DISTINCT o.id)::int AS orders,
       COALESCE(SUM(oi.quantity), 0)::int AS units
FROM days d
LEFT JOIN orders o
  ON o.created_at >= d.day::timestamp AT TIME ZONE 'Europe/Moscow'
 AND o.created_at < (d.day + 1)::timestamp AT TIME ZONE 'Europe/Moscow'
 AND o.status <> 'cancelled'
LEFT JOIN order_items oi ON oi.order_id = o.id
GROUP BY d.day
ORDER BY d.day;

WITH bounds AS (
  SELECT date_trunc('day', now() AT TIME ZONE 'Europe/Moscow')::date AS today
)
SELECT (s.occurred_at AT TIME ZONE 'Europe/Moscow')::date::text AS day,
       SUM(s.total)::numeric(16, 2) AS revenue,
       COUNT(*)::int AS paid_sales,
       SUM(s.margin)::numeric(16, 2) AS margin,
       ROUND(SUM(s.margin) / NULLIF(SUM(s.total), 0) * 100, 1) AS margin_percent
FROM sales s, bounds b
WHERE s.status = 'paid'
  AND s.occurred_at >= (b.today - 29)::timestamp AT TIME ZONE 'Europe/Moscow'
  AND s.occurred_at < (b.today + 1)::timestamp AT TIME ZONE 'Europe/Moscow'
GROUP BY 1
ORDER BY 1;

WITH bounds AS (
  SELECT date_trunc('day', now() AT TIME ZONE 'Europe/Moscow')::date AS today
)
SELECT oi.name,
       oi.sku,
       SUM(oi.quantity)::int AS units,
       SUM(oi.price * oi.quantity)::numeric(16, 2) AS revenue,
       SUM(oi.price * oi.quantity - oi.cost * oi.quantity)::numeric(16, 2) AS margin
FROM order_items oi
JOIN orders o ON o.id = oi.order_id
CROSS JOIN bounds b
WHERE o.status <> 'cancelled'
  AND o.created_at >= (b.today - 29)::timestamp AT TIME ZONE 'Europe/Moscow'
  AND o.created_at < (b.today + 1)::timestamp AT TIME ZONE 'Europe/Moscow'
GROUP BY oi.name, oi.sku
ORDER BY revenue DESC
LIMIT 10;

WITH bounds AS (
  SELECT date_trunc('day', now() AT TIME ZONE 'Europe/Moscow')::date AS today
)
SELECT COALESCE(cp.category, 'accessories') AS category,
       SUM(oi.price * oi.quantity)::numeric(16, 2) AS revenue,
       SUM(oi.quantity)::int AS units
FROM order_items oi
JOIN orders o ON o.id = oi.order_id
LEFT JOIN catalog_products cp ON cp.id = oi.product_id
CROSS JOIN bounds b
WHERE o.status <> 'cancelled'
  AND o.created_at >= (b.today - 29)::timestamp AT TIME ZONE 'Europe/Moscow'
  AND o.created_at < (b.today + 1)::timestamp AT TIME ZONE 'Europe/Moscow'
GROUP BY 1
ORDER BY revenue DESC;

WITH bounds AS (
  SELECT date_trunc('day', now() AT TIME ZONE 'Europe/Moscow')::date AS today
),
lines AS (
  SELECT o.id, o.status, COALESCE(SUM(oi.price * oi.quantity), 0) AS amount
  FROM orders o
  LEFT JOIN order_items oi ON oi.order_id = o.id
  CROSS JOIN bounds b
  WHERE o.created_at >= (b.today - 29)::timestamp AT TIME ZONE 'Europe/Moscow'
    AND o.created_at < (b.today + 1)::timestamp AT TIME ZONE 'Europe/Moscow'
  GROUP BY o.id, o.status
)
SELECT status,
       COUNT(*)::int AS orders,
       SUM(amount)::numeric(16, 2) AS amount,
       ROUND(COUNT(*) FILTER (WHERE status = 'cancelled')::numeric
             / NULLIF(COUNT(*), 0) * 100, 1) AS cancelled_percent
FROM lines
GROUP BY status
ORDER BY orders DESC;

WITH bounds AS (
  SELECT date_trunc('day', now() AT TIME ZONE 'Europe/Moscow')::date AS today
)
SELECT COUNT(*)::int AS refunded_sales,
       COALESCE(SUM(s.total), 0)::numeric(16, 2) AS refunded_amount,
       ROUND(COUNT(*)::numeric / NULLIF(
         (SELECT COUNT(*) FROM sales p, bounds b
          WHERE p.status = 'paid'
            AND p.occurred_at >= (b.today - 29)::timestamp AT TIME ZONE 'Europe/Moscow'
            AND p.occurred_at < (b.today + 1)::timestamp AT TIME ZONE 'Europe/Moscow') + COUNT(*), 0) * 100, 1)
       AS refund_rate_percent
FROM sales s, bounds b
WHERE s.status = 'refunded'
  AND s.occurred_at >= (b.today - 29)::timestamp AT TIME ZONE 'Europe/Moscow'
  AND s.occurred_at < (b.today + 1)::timestamp AT TIME ZONE 'Europe/Moscow';

WITH bounds AS (
  SELECT date_trunc('day', now() AT TIME ZONE 'Europe/Moscow')::date AS today
)
SELECT channel,
       COUNT(*)::int AS paid_sales,
       SUM(total)::numeric(16, 2) AS revenue,
       ROUND(AVG(total), 2) AS average_check
FROM sales, bounds b
WHERE status = 'paid'
  AND occurred_at >= (b.today - 29)::timestamp AT TIME ZONE 'Europe/Moscow'
  AND occurred_at < (b.today + 1)::timestamp AT TIME ZONE 'Europe/Moscow'
GROUP BY channel
ORDER BY revenue DESC;

WITH bounds AS (
  SELECT date_trunc('day', now() AT TIME ZONE 'Europe/Moscow')::date AS today
)
SELECT si.name,
       si.sku,
       SUM(si.quantity)::int AS units,
       SUM(si.price * si.quantity)::numeric(16, 2) AS revenue,
       SUM(si.price * si.quantity - si.cost * si.quantity)::numeric(16, 2) AS margin
FROM sale_items si
JOIN sales s ON s.id = si.sale_id
CROSS JOIN bounds b
WHERE s.status = 'paid'
  AND s.occurred_at >= (b.today - 29)::timestamp AT TIME ZONE 'Europe/Moscow'
  AND s.occurred_at < (b.today + 1)::timestamp AT TIME ZONE 'Europe/Moscow'
GROUP BY si.name, si.sku
ORDER BY revenue DESC
LIMIT 10;

SELECT category,
       COUNT(*)::int AS products,
       COUNT(*) FILTER (WHERE stock > 0)::int AS in_stock,
       COUNT(*) FILTER (WHERE stock = 0)::int AS out_of_stock,
       COUNT(*) FILTER (WHERE stock IS NULL)::int AS no_stock,
       ROUND(AVG(sale_price), 2) AS average_price
FROM market_listings
GROUP BY category
ORDER BY products DESC;

SELECT name, category, stock, reserved_stock,
       (stock - reserved_stock) AS available
FROM market_listings
WHERE stock IS NOT NULL AND stock - reserved_stock <= 0
ORDER BY name
LIMIT 50;

WITH daily AS (
  SELECT day, revenue
  FROM analytics_account_daily
  WHERE day >= (date_trunc('day', now() AT TIME ZONE 'Europe/Moscow')::date - 29)
),
stats AS (
  SELECT AVG(revenue) AS average_revenue, STDDEV_POP(revenue) AS deviation
  FROM daily
)
SELECT d.day::text AS day,
       d.revenue,
       ROUND(((d.revenue - s.average_revenue) / NULLIF(s.deviation, 0))::numeric, 2) AS z_score
FROM daily d
CROSS JOIN stats s
WHERE s.deviation IS NOT NULL
  AND s.deviation > 0
  AND ABS((d.revenue - s.average_revenue) / s.deviation) >= 2
ORDER BY d.day;

WITH bounds AS (
  SELECT date_trunc('day', now() AT TIME ZONE 'Europe/Moscow')::date AS today
)
SELECT COALESCE(SUM(revenue) FILTER (WHERE day >= b.today - 29), 0)::numeric(16, 2) AS revenue_30d,
       COALESCE(SUM(revenue) FILTER (WHERE day >= b.today - 59 AND day < b.today - 29), 0)::numeric(16, 2) AS revenue_previous_30d,
       COALESCE(SUM(orders) FILTER (WHERE day >= b.today - 29), 0)::int AS orders_30d,
       COALESCE(SUM(orders) FILTER (WHERE day >= b.today - 59 AND day < b.today - 29), 0)::int AS orders_previous_30d,
       COALESCE(SUM(margin) FILTER (WHERE day >= b.today - 29), 0)::numeric(16, 2) AS margin_30d
FROM analytics_account_daily, bounds b
WHERE day >= b.today - 59 AND day <= b.today;

WITH bounds AS (
  SELECT date_trunc('day', now() AT TIME ZONE 'Europe/Moscow')::date AS today
)
SELECT e.note,
       COUNT(*)::int AS cancellations,
       MIN(e.created_at)::date::text AS first_at,
       MAX(e.created_at)::date::text AS last_at
FROM order_events e, bounds b
WHERE e.to_status = 'cancelled'
  AND e.created_at >= (b.today - 89)::timestamp AT TIME ZONE 'Europe/Moscow'
GROUP BY e.note
ORDER BY cancellations DESC
LIMIT 20;

WITH bounds AS (
  SELECT date_trunc('day', now() AT TIME ZONE 'Europe/Moscow')::date AS today
),
transitions AS (
  SELECT e.order_id,
         e.to_status,
         e.created_at,
         LAG(e.created_at) OVER (PARTITION BY e.order_id ORDER BY e.created_at) AS previous_at
  FROM order_events e, bounds b
  WHERE e.created_at >= (b.today - 89)::timestamp AT TIME ZONE 'Europe/Moscow'
)
SELECT to_status,
       COUNT(*)::int AS transitions,
       ROUND(AVG(EXTRACT(EPOCH FROM (created_at - previous_at)) / 3600)::numeric, 1) AS average_hours
FROM transitions
WHERE previous_at IS NOT NULL
GROUP BY to_status
ORDER BY average_hours DESC;

SELECT name, brand, category, best_price, sale_price, stock, offers_count
FROM products
WHERE stock > 0
ORDER BY sale_price DESC
LIMIT 10;

WITH days AS (
  SELECT (date_trunc('day', now() AT TIME ZONE 'Europe/Moscow')::date - 29 + day_offset)::date AS day
  FROM generate_series(0, 29) AS day_offset
)
SELECT d.day::text AS day,
       COALESCE(SUM(a.revenue), 0)::numeric(16, 2) AS revenue
FROM days d
LEFT JOIN analytics_account_daily a ON a.day = d.day
GROUP BY d.day
ORDER BY d.day;
