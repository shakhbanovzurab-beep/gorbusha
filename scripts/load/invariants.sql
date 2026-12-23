-- Инварианты торговли после нагрузки: каждая строка — нарушение и сколько их; должно быть 0.
-- Последняя строка — не нарушение: единицы на складе вместе с доставленными. Доставка только
-- переносит их из одной части в другую, поэтому до и после прогона число одно и то же.
--
--   scripts/load/stand.sh check
SELECT 'listing stock differs from its offers' AS check, count(*) AS found
FROM (
    SELECT l.id FROM market_listings l
    JOIN product_offers o ON o.org_id = l.org_id AND o.product_id = l.product_id
    WHERE l.stock IS NOT NULL
    GROUP BY l.id HAVING l.stock <> coalesce(sum(o.stock), 0)
) wrong
UNION ALL
SELECT 'reserved stock differs from held reservations', count(*)
FROM (
    SELECT l.id FROM market_listings l
    LEFT JOIN order_reservations r
        ON r.supplier_org_id = l.org_id AND r.product_id = l.product_id AND r.state = 'held'
    GROUP BY l.id HAVING l.reserved_stock <> coalesce(sum(r.quantity), 0)
) wrong
UNION ALL
SELECT 'more reserved than in stock', count(*) FROM market_listings WHERE reserved_stock > stock
UNION ALL
SELECT 'draft stuck in sending', count(*) FROM order_drafts WHERE status = 'sending'
UNION ALL
SELECT 'reservation state does not match its order', count(*)
FROM order_reservations r JOIN orders o ON o.id = r.order_id
WHERE r.state <> CASE o.status WHEN 'delivered' THEN 'consumed'
                               WHEN 'cancelled' THEN 'released' ELSE 'held' END
UNION ALL
SELECT 'ordered quantity differs from the reservation', count(*)
FROM (
    SELECT r.id FROM order_reservations r
    JOIN order_items i ON i.order_id = r.order_id AND i.product_id = r.product_id
    GROUP BY r.id HAVING r.quantity <> sum(i.quantity)
) wrong
UNION ALL
SELECT 'status written to the timeline twice', count(*)
FROM (
    SELECT order_id FROM order_events GROUP BY order_id, to_status HAVING count(*) > 1
) wrong
UNION ALL
SELECT 'order without lines', count(*)
FROM orders o WHERE NOT EXISTS (SELECT FROM order_items i WHERE i.order_id = o.id)
UNION ALL
SELECT '= units in stock and delivered',
       (SELECT sum(stock) FROM product_offers)
       + (SELECT coalesce(sum(quantity), 0) FROM order_reservations WHERE state = 'consumed');
