# G5 — API access and the open platform

**Goal:** external systems integrate through scoped keys, the `/v1/open` API, signed
webhooks and a Telegram bot; the account manages all of it from Settings › API.

**Depends on:** G1–G3. **Blocks:** nothing after it; G6/G8 consume its event and log
conventions.

## Delivered

1. **Keys and scopes.** `api_keys` keeps the lookup prefix and SHA-256 of the secret; the
   secret is shown once. Scopes per account kind, expiry, four rate plans,
   create/list/update/revoke/delete, and `team` for management. Test keys are refused until a
   real sandbox exists: they would otherwise act on live account data. A SECURITY DEFINER
   function finds a key before a tenancy exists; a revoked key fails at once.
2. **Open reads.** Products with the best offer, stock by SKU, the supplier's own purchase
   prices, the supplier directory, one side's orders, the supplier's client stores and a
   store's sales, all with keyset cursors and no markup or internal fields. Purchase prices
   and markup never reach a store (inv-8).
3. **Open writes.** Purchase price and stock by SKU, order create/move through the cabinet
   state machine, and sale ingestion. `Idempotency-Key` replays the first answer from
   `api_idempotency`; each write emits the cabinet's outbox event.
4. **Rate limits and journal.** A GCRA limit per key (60/300/600/3000 per minute) answers 429
   with `Retry-After`. Every accepted call writes one monthly-partition log row with the key
   name snapshot, path, status, duration, error, request id and IP, never the secret or body.
   `/overview` and `/logs` read it.
5. **Webhooks.** Endpoint CRUD, secret shown once and Fernet-encrypted, SSRF-guarded HTTPS
   receivers, HMAC `t=<unix>,v1=…` over `<t>.<body>`, no redirects, three attempts with 5 s
   doubling to 120 s, delivery history and failure counts.
6. **Telegram.** One bot per account: `getMe`, encrypted token, webhook secret, pause and
   disconnect, webhook and polling modes, and commands scoped by account kind — a supplier
   gets `/price`, `/stock`, `/orders`; a store gets `/orders`, `/sale`. Connecting and mode
   changes set Telegram's native «Меню» button and command list. All use the same open
   services.
7. **Playground.** A safe GET runs as the chosen key and returns status, duration, request id
   and body; it writes the same request log.
8. **Frontend.** Settings › API reads and writes `/v1/api-access/{account}/*`; the mock
   handlers are gone. Sales scopes and the `sale.recorded` event joined the picker.

## API surface

`/v1/api-access/{account}/{overview,keys,logs,webhooks,telegram,playground}`;
`/v1/open/catalog/products`, `/catalog/stock`, `/prices`, `/stock/{sku}`, `/orders`,
`/orders/{id}`, `/suppliers`, `/stores`, `/sales`; `POST /v1/telegram/webhook/{account}`.

## Verified

- Backend: key hashing/compare, scope matrix, revoked/expired key, RLS isolation, open read
  projections, price/stock writes, order create/move, sale idempotency, rate limit with
  `Retry-After`, request log/overview, SSRF matrix, signature verification, retry rows,
  Telegram connection/commands/disconnect, playground log.
- Frontend: **551 tests**, typecheck, React Doctor **100**, build; Settings › API lists and
  creates a real key against the local backend.
- The public route snapshot, OpenAPI document and generated client were regenerated.

## Deferred by design

- A real BotFather token and a real external webhook receiver are operational credentials,
  not code: the adapter and signature path are tested with doubles. G7 may add support
  notifications on the same connection.
- The Telegram `events` selection is stored for notifications; the command path is complete.
- The open API accepts only its documented GET/PUT/POST/PATCH routes; a generated public docs
  site is G9.
