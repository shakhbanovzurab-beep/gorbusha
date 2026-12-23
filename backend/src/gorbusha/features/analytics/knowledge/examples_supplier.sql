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

SELECT name, brand, category, best_price, sale_price, stock, offers_count
FROM products
WHERE stock > 0
ORDER BY sale_price DESC
LIMIT 10;

WITH bounds AS (
  SELECT date_trunc('day', now() AT TIME ZONE 'Europe/Moscow')::date AS today
)
SELECT oi.name,
       SUM(oi.quantity)::int AS units,
       SUM(oi.price * oi.quantity)::numeric(16, 2) AS revenue,
       SUM((oi.price - oi.cost) * oi.quantity)::numeric(16, 2) AS margin
FROM order_items oi
JOIN orders o ON o.id = oi.order_id
CROSS JOIN bounds b
WHERE o.status <> 'cancelled'
  AND o.created_at >= (b.today - 29)::timestamp AT TIME ZONE 'Europe/Moscow'
  AND o.created_at < (b.today + 1)::timestamp AT TIME ZONE 'Europe/Moscow'
GROUP BY oi.name
ORDER BY margin DESC
LIMIT 10;
