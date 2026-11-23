# Sales API

`features/store-sales` reads the store's sales from `GET /v1/sales` with
`X-Portal-Role: store`. The screen asks for the whole loaded range once and keeps its
existing period, channel and search filters over the returned rows; the API also accepts
the same filters plus a keyset cursor for other clients.

Incoming sales are written by `POST /v1/open/sales` with an `Idempotency-Key` and a unique
`external_id`. The Telegram bot bridge is `POST /v1/open/sales/telegram`; it stores the bot
username shown on the sale. The UI does not create sales.
