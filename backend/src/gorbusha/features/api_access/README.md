# api_access

The external boundary of the platform (G5): scoped API keys, the `/v1/open` API, request
logs, signed webhooks, a Telegram bot and the playground.

G5.1 adds the slice, `api_keys`, `api_request_logs`, `webhook_endpoints`,
`webhook_deliveries` and `telegram_connections`. A key is `sk_live_<kind>_<random>`; only its
lookup prefix and SHA-256 are stored, and the secret is shown once. Scopes are checked
against the account kind, and `team` is required to manage the account's keys. A
SECURITY DEFINER function finds a key by prefix before any account scope exists; every
accepted call touches the key in its account's scope.

G5.2 adds the read side of `/v1/open`: products with the best offer, stock by SKU, purchase
prices, the supplier directory, one side's orders, the supplier's client stores and a store's
sales. Each route checks the key's scope; a store and a supplier see different projections.
The open catalogue reads the same safe market views as the cabinet, so markup and internal
ids never leave the platform.

G5.3 adds the writes: a supplier updates a purchase price or stock by SKU, a store creates a
real order from SKUs and either side moves it through the order state machine, and a store
records a sale. `Idempotency-Key` replays the first answer and binds the request print, so
another body under the same key is refused; the order itself also carries the key under a
unique index, and the sale path keeps the key on the sale. Each write emits the same outbox
event as the cabinet, ready for webhooks.

G5.4 puts a GCRA limit on every key (`60/300/600/3000` per minute, the key's own plan) and
answers 429 with `Retry-After`. Each accepted call writes one `api_request_logs` row with
the key's name snapshot, method, path, status, duration, error code, request id and IP —
never the secret or body. The journal is read by `/logs` with key/outcome/search filters and
summarised by `/overview`; partitions keep four months.

G5.5 adds webhook endpoints: a public HTTPS URL is resolved and every answer must be a
global address, so loopback, private and link-local targets are refused; redirects are
off. The signing secret is Fernet-encrypted and shown once. Each delivery is
`t=<unix>,v1=HMAC-SHA256(secret, "<t>.<body>")`, stored with its payload, retried at 5 s
doubling to 120 s for three attempts, and visible in the endpoint's history.

G5.6 adds one Telegram bot per account: the token is checked with `getMe`, stored encrypted,
and the webhook secret protects `/v1/telegram/webhook/{account}`. Commands update price and
stock, list orders and record a sale; polling is the fallback mode. Each update is
remembered by its own key in the effect ledger and confirmed to Telegram only once it is handled,
so a restart neither loses nor repeats it (ADR 0114). Connecting sets the
native «Меню» button (`setChatMenuButton`) and its command list (`setMyCommands`), matching
the account kind or the open showcase; the menu is refreshed when the showcase opens or
closes and once on the first update of an existing connection. G5.7 adds the playground:
a safe GET runs as the chosen key, returns status/duration/request id/body and writes the
same request log as an external call.
