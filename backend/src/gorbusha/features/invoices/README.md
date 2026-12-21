# Invoices

Shareable links to order and sale invoice PDFs that live three days ([ADR 0111](../../../../../docs/adr/0111-shareable-invoice-links.md)).

## Public surface

- Port `invoices.links` (`contracts`): `publish(SharedInvoice) -> PublishedInvoice` stores the rendered PDF and returns `{url, expires_at, short_url}`. Orders and sales call it from `POST /v1/orders/{id}/invoice/link` and `POST /v1/sales/{id}/invoice/link`; with `?short=true` (the cabinet's «copy link») the link is also shortened through clck.ru while the PDF uploads, and `short_url` is `null` when clck.ru does not answer.
- `GET /v1/invoices/{token}` — public: the PDF inline; an unknown or expired token is redirected to `/app/invoice-unavailable`. 30 requests per minute per address.

## Flow

1. `application/links.py` puts the PDF under `invoices/{org}/{link}.pdf`, then writes the `invoice_links` row in the account's scope; a failed row deletes the object at once.
2. The public read looks the token's SHA-256 up through `invoices_public_link` (`SECURITY DEFINER`, live rows only) and streams the object back.
3. `invoices.purge` (every 6 hours, bulk queue) deletes expired objects, then their rows, in batches of 500.

## Data

`invoice_links`: company isolation by `org_id`; the application role may select and insert, the sweep role select and delete. Account data: `Treatment.EXPIRES`.

## Observability

Logs carry the link id and the subject kind only; tokens, object keys and file names never enter logs.
