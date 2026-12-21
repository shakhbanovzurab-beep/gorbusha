# 0111 — Invoice PDFs are shared by a link that lives three days

- **Status:** decided by the owner on 2026-12-21.
- **Context:** «Накладная PDF» of an order (supplier) or a sale (store) rendered the PDF on an
  authenticated request and opened it as a `blob:` address. Such an address exists only in that
  tab and was revoked after a minute, so it could not be sent to anyone. The owner wants a
  working link that keeps the invoice for three days and can be shared.

## Decision

1. A new `invoices` slice owns `invoice_links` (company-isolated, the sweep role reads and
   deletes). Orders and sales publish through its port `invoices.links`
   (`POST /v1/orders/{id}/invoice/link`, `POST /v1/sales/{id}/invoice/link`).
2. Publishing renders the invoice once and stores the PDF in the bucket under
   `invoices/{org}/{link}.pdf`: the link shows the document as it was when it was shared.
3. The link is `{public base}/v1/invoices/{token}`: 32 random bytes, only the SHA-256 is stored,
   looked up by the `SECURITY DEFINER` function `invoices_public_link`, which ignores expired rows.
   The route answers the PDF itself inline, so the address bar keeps the shareable link (a
   presigned bucket address lives minutes). 30 opens per minute per address.
4. An unknown or expired token is redirected (303) to `/app/invoice-unavailable`, a cabinet page
   that explains it in the visitor's language.
5. `invoices.purge` runs every 6 hours: expired snapshots are deleted from the bucket, then their
   rows. The rows are `Treatment.EXPIRES` in the account-data registry.
6. The cabinet opens the link in a new tab and offers «Скопировать ссылку на накладную» next to
   it. The old `GET …/invoice` routes stay for compatibility.
7. Copying asks for a short link (owner's request, 2026-12-21): `?short=true` makes the publish
   also shorten the link through clck.ru (`core/short_links.py`, shared with file shares),
   concurrently with the bucket upload, and return it as `short_url`. Opening does not ask, so it
   never waits for clck.ru. When clck.ru fails or takes over 3 seconds, `short_url` is `null` and
   the cabinet copies the full link.

## Consequences

- Anyone holding the link sees the invoice — the parties' names, phones and the lines — for
  three days, as with any document sent by link. A new click makes a new link; links cannot be
  revoked early.
- One more table, one migration, one public route and a periodic task.
- A copied link passes through Yandex's clck.ru: Yandex learns the full link with its token and
  could open the invoice; the short link keeps redirecting after three days, to the
  "unavailable" page.
