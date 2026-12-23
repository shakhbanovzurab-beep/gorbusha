-- Данные нагрузочного стенда (docs/runbooks/load-testing.md): 4 поставщика, магазины, каталог,
-- история заказов и продаж. Только для базы gorbusha_load: первый оператор откажется от другой.
-- Идентификаторы выводятся из имён (md5), поэтому нагрузочный клиент знает их без чтения базы.
--
-- Переменные psql: stores, products (на поставщика), vendors (на поставщика), orders, sales.
\set ON_ERROR_STOP on
SELECT current_database() = 'gorbusha_load' AS is_load_database \gset
\if :is_load_database
\else
  \echo 'seed.sql: откажитесь от этой базы, нужна gorbusha_load'
  \quit 3
\endif

BEGIN;
SET LOCAL synchronous_commit = off;

CREATE TEMP TABLE accounts ON COMMIT DROP AS
SELECT kind, n,
       md5(kind || '-user-' || n)::uuid AS user_id,
       md5(kind || '-org-' || n)::uuid AS org_id
FROM (SELECT 'supplier' AS kind, n FROM generate_series(1, 4) n
      UNION ALL
      SELECT 'store', n FROM generate_series(1, :stores) n) source;

INSERT INTO users (id, email, full_name, language, email_verified_at)
SELECT user_id, kind || n || '@load.invalid', kind || ' ' || n, 'ru', now() FROM accounts;

INSERT INTO organizations (id, slug, name, kind, status, city, address, contact_name, phone, created_by)
SELECT org_id, 'load-' || kind || '-' || n, initcap(kind) || ' ' || n, kind, 'active', 'Москва',
       'ТЦ Пример, павильон ' || n, 'Контакт ' || n, '+7 900 000-00-00', user_id
FROM accounts;

INSERT INTO memberships (id, org_id, user_id, role, job_title)
SELECT md5(kind || '-member-' || n)::uuid, org_id, user_id, 'owner', 'head' FROM accounts;

INSERT INTO supplier_profiles (org_id, rating, min_order, directory_status)
SELECT org_id, 4.5, 0, 'verified' FROM accounts WHERE kind = 'supplier';
INSERT INTO store_profiles (org_id, profile)
SELECT org_id, 'Электроника' FROM accounts WHERE kind = 'store';

INSERT INTO vendors (id, org_id, name, normalized_name)
SELECT md5('vendor-' || a.n || '-' || v)::uuid, a.org_id, 'Вендор ' || v, 'вендор ' || v
FROM accounts a, generate_series(1, :vendors) v WHERE a.kind = 'supplier';

INSERT INTO price_lists (id, org_id, vendor_id, file_name, file_key, status, items_count, processed_at)
SELECT md5('list-' || a.n || '-' || v)::uuid, a.org_id, md5('vendor-' || a.n || '-' || v)::uuid,
       'price-' || v || '.xlsx', 'load/' || a.n || '/' || v, 'ready', :products, now()
FROM accounts a, generate_series(1, :vendors) v WHERE a.kind = 'supplier';

-- Первые десять товаров каждого поставщика редкие: за них магазины соревнуются в `trade`.
-- Треть товаров общая у всех поставщиков (один ключ): витрина сравнивает предложения.
CREATE TEMP TABLE goods ON COMMIT DROP AS
SELECT a.n AS supplier, a.org_id, p,
       md5('product-' || a.n || '-' || p)::uuid AS product_id,
       CASE WHEN p % 3 = 0 THEN 'shared' ELSE 's' || a.n END || '|' || p AS key,
       (ARRAY['Apple', 'Samsung', 'Xiaomi', 'Dyson', 'Sony', 'Honor', 'JBL', 'Google'])[1 + p % 8] AS brand,
       (ARRAY['64GB', '128GB', '256GB', '512GB', '1TB'])[1 + p % 5] AS storage,
       (ARRAY['Black', 'White', 'Blue', 'Green', 'Pink', 'Silver'])[1 + p % 6] AS color,
       (ARRAY['phones', 'tablets', 'laptops', 'audio', 'watches', 'accessories'])[1 + p % 6] AS category,
       (5000 + (p * 7919) % 150000)::numeric(14, 2) AS price,
       CASE WHEN p <= 10 THEN 200 ELSE 100000 END AS stock
FROM accounts a, generate_series(1, :products) p WHERE a.kind = 'supplier';

INSERT INTO catalog_products (id, org_id, key, name, brand, storage, color, category)
SELECT product_id, org_id, key, brand || ' Model ' || p || ' ' || storage || ' ' || color,
       brand, storage, color, category
FROM goods;

INSERT INTO product_offers (id, org_id, product_id, price_list_id, vendor_id, price, sale_price,
                            place_kind, place_code, stock, sku, price_date, in_stock)
SELECT md5('offer-' || g.supplier || '-' || g.p || '-' || v)::uuid, g.org_id, g.product_id,
       md5('list-' || g.supplier || '-' || v)::uuid, md5('vendor-' || g.supplier || '-' || v)::uuid,
       g.price + v * 100, round((g.price + v * 100) * 1.03, 2),
       'country', (ARRAY['US', 'JP', 'HK', 'AE', 'EU'])[1 + (g.p + v) % 5],
       g.stock, 'SKU-' || g.supplier || '-' || g.p || '-' || v, current_date, true
FROM goods g, generate_series(1, :vendors) v;

INSERT INTO market_listings (id, org_id, product_id, best_offer_id, name, brand, purchase_price,
                             sale_price, stock, sku, category)
SELECT md5('listing-' || supplier || '-' || p)::uuid, org_id, product_id,
       md5('offer-' || supplier || '-' || p || '-1')::uuid,
       brand || ' Model ' || p || ' ' || storage || ' ' || color, brand,
       price + 100, round((price + 100) * 1.03, 2), stock * :vendors,
       'SKU-' || supplier || '-' || p || '-1', category
FROM goods;

CREATE TEMP TABLE past_orders ON COMMIT DROP AS
SELECT o, md5('order-' || o)::uuid AS order_id, 1 + o % 4 AS supplier, 1 + (o / 4) % :stores AS store,
       (ARRAY['delivered', 'delivered', 'delivered', 'cancelled', 'shipped'])[1 + o % 5] AS status,
       now() - (o % 365) * interval '1 day' - (o % 86400) * interval '1 second' AS moment
FROM generate_series(1, :orders) o;

INSERT INTO orders (id, number, org_id, supplier_org_id, store_name, supplier_name, status, payment,
                    created_at, updated_at)
SELECT order_id, 'LOAD-' || o, md5('store-org-' || store)::uuid, md5('supplier-org-' || supplier)::uuid,
       'Store ' || store, 'Supplier ' || supplier, status, 'paid', moment, moment
FROM past_orders;

INSERT INTO order_items (id, order_id, org_id, supplier_org_id, product_id, name, sku, quantity, price,
                         cost, created_at)
SELECT md5('item-' || o.o || '-' || line)::uuid, o.order_id, md5('store-org-' || store)::uuid,
       md5('supplier-org-' || o.supplier)::uuid, g.product_id, g.brand || ' Model ' || g.p,
       'SKU-' || g.supplier || '-' || g.p || '-1', 1 + line, round((g.price + 100) * 1.03, 2),
       g.price + 100, o.moment
FROM past_orders o
CROSS JOIN generate_series(1, 4) line
JOIN goods g ON g.supplier = o.supplier AND g.p = 1 + (o.o * 13 + line * 101) % :products;

INSERT INTO order_events (id, order_id, org_id, supplier_org_id, from_status, to_status, actor_side, created_at)
SELECT md5('event-' || o || '-' || step)::uuid, order_id, md5('store-org-' || store)::uuid,
       md5('supplier-org-' || supplier)::uuid,
       (ARRAY[NULL, 'sent', 'processing'])[step], (ARRAY['sent', 'processing', status])[step],
       (ARRAY['store', 'supplier', 'supplier'])[step], moment + step * interval '1 hour'
FROM past_orders, generate_series(1, 3) step;

INSERT INTO sales (id, org_id, number, external_id, channel, status, customer, total, cost, margin, occurred_at)
SELECT md5('sale-' || s)::uuid, md5('store-org-' || (1 + s % :stores))::uuid, 'LOADSALE-' || s,
       'load-' || s, (ARRAY['retail', 'telegram', 'site'])[1 + s % 3], 'paid', 'Покупатель ' || s,
       20000, 15000, 5000, now() - (s % 365) * interval '1 day'
FROM generate_series(1, :sales) s;

INSERT INTO sale_items (id, sale_id, org_id, sku, name, quantity, price, cost)
SELECT md5('saleitem-' || s || '-' || line)::uuid, md5('sale-' || s)::uuid,
       md5('store-org-' || (1 + s % :stores))::uuid, 'SKU-1-' || (1 + (s * 7 + line) % :products) || '-1',
       'Товар ' || line, 1, 10000, 7500
FROM generate_series(1, :sales) s, generate_series(1, 2) line;

COMMIT;
ANALYZE;
