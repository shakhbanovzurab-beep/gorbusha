# Messaging API

`features/messenger` reads and writes one account's conversations through
`/v1/conversations` with `X-Portal-Role: store|supplier` (the portal is taken from the
path). `GET /v1/conversations` is the list, `POST` opens a direct conversation with
`counterpart_account_id`, and `?chat=<counterpart account id>` on either messages page is
turned into that `POST` before the conversation is selected.

## History and sends

`GET /v1/conversations/{id}/messages?limit=50` fills the pane. A send is optimistic: the
bubble appears with a `client_id`, `POST .../messages` stores it and the socket echo is
matched by `client_id` or the stored id, so one retry remains one bubble. Edits, deletes,
reactions and pins use the same optimistic/merge path; a failure reloads the history.
Attachments are uploaded first with purpose `message_attachment` through the cabinet's
`/v1/me/uploads*` flow, then sent as `{upload_id}`; the stored row carries the signed URL.

## Socket

The browser takes a one-use ticket from `POST /v1/ws/tickets` and connects to
`WS /v1/ws/messaging`; `hello` carries the ticket, the protocol version and the account id.
The client subscribes to every loaded conversation and replays subscriptions after a
reconnect. Frames update the same store: `message`, `message.updated`, `message.deleted`,
`read`, `typing`, `presence` and `conversation.pinned`. REST remains the source of truth;
a reconnect asks for history after the last `seq`.

## Local development

`npm run dev:api` proxies `/v1/ws/messaging` and `/v1/ws/voice` to the separate WS role on
port 8001 (`BACKEND_WS_URL`), while HTTP and the ticket route stay on the API on port 8000.
Run both roles: `gorbusha api` and `HTTP_PORT=8001 OPS_PORT=9102 gorbusha ws`.
