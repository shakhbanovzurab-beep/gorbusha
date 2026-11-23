# Catalogue API

The supplier's Products screens use the account API for price lists, the catalogue, markup, SQL, saved
views, exports and automation. The API client uses the generated OpenAPI types in
`src/lib/api/generated/schema.d.ts`.

## Upload flow

1. `POST /v1/me/uploads` with `purpose: "price_list"`, the file name, content type and size.
2. PUT each returned part link to S3 with the given headers.
3. `POST /v1/me/uploads/{id}/complete`.
4. `POST /v1/catalog/vendors {name}` when the supplier is new.
5. `POST /v1/catalog/price-lists {vendor_id, kind: "price", upload_id, comment}`.
6. Poll `GET /v1/catalog/price-lists/{id}` until `ready` or `failed`.

`GET /v1/catalog/price-lists` fills the table; `PUT .../{id}/file` replaces a file; `DELETE .../{id}` removes
the list and its offers. The API client uses the generated OpenAPI types in
`src/lib/api/generated/schema.d.ts`. When a list finishes parsing, the prices store bumps
`catalogRevision`; the catalogue screen reloads its rows, so new products appear without a page reload.

Adding a supplier posts `/v1/catalog/vendors`. A duplicate name (`vendor_exists`) reloads the vendor list and
picks the existing supplier; any other failure stays under the row and is shown in a toast, so the form never
fails silently.

The worker `catalog.parse_price_list` parses the file on the `bulk` queue. A failed list shows its
`error_code` and row report; a replacement keeps the old offers until the new parse succeeds. Offers keep
an ISO country code; the catalogue renders it as a Russian name (`JP` → «Япония»), never as a flag.

## Development

The tabs call `/v1` directly, so local development uses `npm run dev:api` with the backend, S3 and a
`workers --queue bulk` process. The worker parses price lists and builds export files; automation runs queue
a full listing rebuild.

## Catalogue, markup and exports

- `GET /v1/catalog/products` fills the catalogue; the best offer's `vendor_id` keeps supplier filters and
  vendor markup rules working.
- Markup rules use `/v1/catalog/markup-rules`; per-product and bulk overrides use
  `/v1/catalog/products/.../override`.
- Saved views are personal rows in `/v1/catalog/views`; the toolbar stores the same filter shape exports use.
- `POST /v1/catalog/query` runs the restricted SQL; the client renders its columns and rows.
- `POST /v1/catalog/exports` queues CSV/XLSX/Markdown and the client polls until the signed link is ready.
  PDF is not offered until a Unicode font is bundled.
- `/v1/catalog/automation` stores settings, a manual run and the last 20 runs. Auto-update is disabled in the
  UI because the backend refuses it without a source (`auto_update_unavailable`).
