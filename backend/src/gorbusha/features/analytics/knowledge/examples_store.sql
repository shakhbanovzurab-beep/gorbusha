SELECT COALESCE(NULLIF(category, ''), 'uncategorized') AS category,
       COUNT(*)::int AS products,
       ROUND(AVG(purchase_price), 2) AS average_purchase,
       ROUND(MIN(purchase_price), 2) AS min_purchase,
       ROUND(MAX(purchase_price), 2) AS max_purchase,
       COALESCE(SUM(stock_adjustment), 0)::int AS base_stock
FROM store_products
WHERE manual AND hidden_at IS NULL AND purchase_price IS NOT NULL
GROUP BY 1
ORDER BY products DESC
LIMIT 20;

SELECT s.category,
       COUNT(*) FILTER (WHERE s.retail_price IS NOT NULL)::int AS explicit_prices,
       COUNT(*) FILTER (WHERE s.retail_price IS NULL AND s.purchase_price IS NOT NULL)::int AS derived_from_markup,
       ROUND(AVG(s.purchase_price), 2) AS average_purchase,
       ROUND(AVG(s.retail_price), 2) AS average_explicit_retail
FROM store_products s
WHERE s.manual AND s.hidden_at IS NULL
GROUP BY s.category
ORDER BY s.category;

SELECT kind, value
FROM store_markups;

SELECT s.sku,
       s.name,
       s.purchase_price,
       MIN(m.sale_price) AS best_supplier_sale_price,
       COUNT(DISTINCT m.supplier_id) AS suppliers
FROM store_products s
JOIN market_catalog m ON lower(trim(m.sku)) = lower(trim(s.sku))
WHERE s.manual AND s.hidden_at IS NULL AND s.purchase_price IS NOT NULL
GROUP BY s.id, s.sku, s.name, s.purchase_price
ORDER BY s.purchase_price DESC
LIMIT 20;

SELECT category,
       COUNT(*)::int AS listings,
       COUNT(*) FILTER (WHERE stock > 0)::int AS in_stock,
       COUNT(*) FILTER (WHERE stock = 0)::int AS out_of_stock,
       COUNT(*) FILTER (WHERE stock IS NULL)::int AS no_stock,
       ROUND(AVG(sale_price), 2) AS average_sale_price
FROM market_catalog
GROUP BY category
ORDER BY listings DESC
LIMIT 20;

SELECT supplier_id,
       COUNT(*)::int AS offers,
       COUNT(DISTINCT catalog_product_id)::int AS products,
       ROUND(MIN(price), 2) AS min_price,
       ROUND(MAX(price), 2) AS max_price
FROM market_offers
GROUP BY supplier_id
ORDER BY offers DESC
LIMIT 20;

WITH best AS (
  SELECT lower(trim(sku)) AS sku_key,
         min(sale_price) AS best_price,
         count(DISTINCT supplier_id) AS suppliers
  FROM market_catalog
  WHERE sku IS NOT NULL
  GROUP BY 1
)
SELECT s.category AS category,
       count(*)::int AS goods,
       count(b.sku_key)::int AS matched,
       ROUND(AVG((s.purchase_price - b.best_price) / NULLIF(b.best_price, 0) * 100), 1) AS avg_overpay_pct
FROM store_products s
LEFT JOIN best b ON b.sku_key = lower(trim(s.sku))
WHERE s.hidden_at IS NULL AND s.purchase_price IS NOT NULL
GROUP BY s.category
ORDER BY goods DESC
LIMIT 20;

SELECT m.supplier_name AS supplier,
       COUNT(DISTINCT s.id)::int AS matched_goods,
       ROUND(AVG((s.purchase_price - m.sale_price) / NULLIF(m.sale_price, 0) * 100), 1) AS avg_overpay_pct
FROM store_products s
JOIN market_catalog m ON lower(trim(m.sku)) = lower(trim(s.sku))
WHERE s.hidden_at IS NULL AND s.purchase_price IS NOT NULL
GROUP BY m.supplier_name
ORDER BY matched_goods DESC
LIMIT 20;
