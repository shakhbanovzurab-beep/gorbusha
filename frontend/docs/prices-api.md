# Price lists API

The supplier's Products › Prices tab uploads Excel/CSV files through the account API.

## Upload flow

1. `POST /v1/me/uploads` with `purpose: "price_list"`, the file name, content type and size.
2. PUT each returned part link to S3 with the given headers.
3. `POST /v1/me/uploads/{id}/complete`.
4. `POST /v1/catalog/vendors {name}` when the supplier is new.
5. `POST /v1/catalog/price-lists {vendor_id, kind: "price", upload_id, comment}`.
6. Poll `GET /v1/catalog/price-lists/{id}` until `ready` or `failed`.

`GET /v1/catalog/price-lists` fills the table; `PUT .../{id}/file` replaces a file; `DELETE .../{id}` removes
the list and its offers. The API client uses the generated OpenAPI types in
`src/lib/api/generated/schema.d.ts`.

The worker `catalog.parse_price_list` parses the file on the `bulk` queue. A failed list shows its
`error_code` and row report; a replacement keeps the old offers until the new parse succeeds.

## Development

The tab calls `/v1` directly, so local development uses `npm run dev:api` with the backend, S3 and a
`workers --queue bulk` process. The remaining catalogue tabs are still demo stores until G1.8b.
