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
