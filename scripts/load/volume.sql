-- Объём для проверки планов запросов: полмиллиона продаж поверх seed.sql.
--
--   scripts/load/stand.sh psql < scripts/load/volume.sql
INSERT INTO sales (id, org_id, number, external_id, channel, status, customer, total, cost, margin, occurred_at)
SELECT md5('vsale-' || s)::uuid, md5('store-org-' || (1 + s % 200))::uuid, 'VOL-' || s, 'vol-' || s, 'retail', 'paid', 'П', 20000, 15000, 5000, now() - (s % 365) * interval '1 day' - (s % 86400) * interval '1 second'
FROM generate_series(1, 500000) s;
INSERT INTO sale_items (id, sale_id, org_id, sku, name, quantity, price, cost)
SELECT md5('vitem-' || s || '-' || line)::uuid, md5('vsale-' || s)::uuid, md5('store-org-' || (1 + s % 200))::uuid, 'SKU-1-' || (1 + (s * 7 + line) % 3000) || '-1', 'Товар ' || line, 1, 10000, 7500 FROM generate_series(1, 500000) s, generate_series(1, 2) line;
ANALYZE sales; ANALYZE sale_items;
