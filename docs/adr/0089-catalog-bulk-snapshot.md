# 0089 — The whole catalogue as one prepared, versioned response

- **Status:** accepted in the owner's task on 2026-12-06; amended by
  [ADR 0115](0115-every-wait-and-buffer-is-bounded.md) (one build at a time, the fingerprint).
- **Context:** the cabinet's supplier catalogue and the store market loaded their full
  data by walking `/v1/catalog/products` and `/v1/catalog/market` in pages of 100. On the
  2 929-product test catalogue that was 30 sequential HTTP requests and 180–210 SQL
  statements; the supplier page's totals repeated a correlated offer count over every
  product on every page. The measured full load was 12–53 s depending on the PostgreSQL
  plan, and a table that kept every row in the DOM could not stay smooth at that size.

## Decision

1. **One request per view.** `GET /api/v2/catalog/bulk` returns every supplier row;
   `GET /api/v2/catalog/market/bulk` returns every market row. The page endpoints stay
   untouched: filters, keyset pagination and the native contract do not change.
2. **PostgreSQL remains the source of truth.** A snapshot is only a derived, complete
   body. Every read compares a cheap fingerprint of the catalogue (`count`, `max
   updated_at`, supplier or vendor identity) with the snapshot's fingerprint; a mismatch
   rebuilds before anything is served. A cache outage, a miss or a corrupted value reads
   PostgreSQL and publishes what it built. The response says `database` or `cache` in
   `X-Catalog-Snapshot-Source`.
3. **Versioning and atomic switch.** The snapshot is one gzipped JSON body with a version,
   generation time, fingerprint and row count in a header line. The body is written under
   one cache key; a single `SET` replaces the previous complete version. A reader can see
   the old complete version or the new complete version, never a half-built one. The body
   is served from Redis with `ETag`, `Vary: Accept-Encoding`, `Cache-Control: private,
   max-age=0, must-revalidate` and `X-Catalog-Snapshot-Age`; `If-None-Match` answers 304.
4. **Automatic rebuild after import.** The parse task that commits a price list rebuilds
   both snapshots once the import has committed. A rebuild failure never fails the
   import: it is logged and counted, and the next read rebuilds from PostgreSQL.
5. **One consistent read.** The rows and the fingerprint are read in one
   `REPEATABLE READ` transaction. The supplier read joins products, listings, best offers
   and vendors once and counts offers and place overlap from one offer projection; the
   market read uses `market_catalog_bulk`, a view without the page's per-row counts, and
   folds `offers_count` and `supplier_count` once. Bulk joins run with
   `SET LOCAL enable_nestloop = off`: a nested loop over thousands of rows is
   quadratic, and import-fresh statistics are not available at rebuild time.
6. **The page endpoints remain the detailed path.** Filtering, keyset pagination, detail
   reads and the existing OpenAPI contract stay as they are; the bulk snapshot is the
   unfiltered complete body the cabinet filters locally. The market view deliberately
   exposes only sale fields; purchase price and markup never enter the snapshot.
7. **Compression.** A gzip middleware compresses ordinary API responses above 1 KB. The
   snapshot is compressed once at build time and served with `Content-Encoding: gzip`;
   Brotli is not available in the edge image without adding a module, so gzip is the
   negotiated encoding.
8. **Virtualized tables.** The supplier and market tables render only the rows around the
   viewport with `@tanstack/react-virtual`. Each product is one measured `<tbody>` with
   its main row and optional offers, so expansion does not desynchronise row positions.

## Consequences

- New view `market_catalog_bulk` and its migration.
- New endpoints under `/api/v2`; the edge and the Vite proxy route that prefix.
- Cache keys live in the existing LRU cache, namespace `catalog.bulk.v1`, TTL 15 minutes.
  Losing the cache costs one rebuild, never data.
- Measured on the 2 929-product test catalogue: cold HTTP supplier body 0.47–0.55 s,
  warm 12–14 ms, gzip 124 KB from 2.31 MB JSON; market cold 0.36–0.48 s, warm 15 ms.
  The virtualized table mounts 21 rows in jsdom in 102 ms where the plain table mounts
  2 929 rows in 363 ms.
- The supplier snapshot is per account; the market snapshot is per data home, because the
  market view is the same for every store.
