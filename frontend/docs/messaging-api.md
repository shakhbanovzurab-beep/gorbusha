# Messaging API

`features/messenger` reads and writes one account's conversations through
`/v1/conversations` with `X-Portal-Role: store|supplier` (the portal is taken from the
path). `GET /v1/conversations` is the list, `POST` opens a direct conversation with
`counterpart_account_id`, and `?chat=<counterpart account id>` on either messages page is
turned into that `POST` before the conversation is selected.

## History and sends

`GET /v1/conversations/{id}/messages?limit=50` fills the pane. A send is optimistic: the
bubble appears with a `client_id`, `POST .../messages` stores it and the socket echo is
matched by `client_id` or the stored id, so one retry remains one bubble. Unsent text waits in
IndexedDB (`model/outbox.ts`) and leaves in order after a reconnect or a restart. Edits, deletes,
reactions and pins are optimistic; a failure puts the previous state back.
Attachments are uploaded first with purpose `message_attachment` through the cabinet's
`/v1/me/uploads*` flow, then sent as `{upload_id}`; the stored row carries the signed URL.

## Socket

The browser takes a one-use ticket from `POST /v1/ws/tickets` and connects to
`WS /v1/ws/messaging`; `hello` carries the ticket, the protocol version and the account id.
The client subscribes to every loaded conversation and replays subscriptions after a
reconnect. Frames update the same store: `message`, `message.updated`, `message.deleted`,
`read`, `typing`, `presence` and `conversation.pinned`. REST remains the source of truth.
Frames carry the conversation's `revision`: the next number is applied, and after a gap or a
reconnect `model/sync.ts` reads `.../messages/changes?after_revision=N`, which also returns edits,
reactions and deletions. `delivered` and `read` receipts go out through the socket.

## Calls

`GET /v1/calls/ice-servers` gives the relay before a call. `model/call-session.ts` holds one
`RTCPeerConnection`; the server decides who answered and how the call ended, and the client shows
it ([ADR 0112](../../docs/adr/0112-messenger-sync-delivery-and-server-owned-calls.md)). Pushes about
calls are handled by `src/pwa/call-display.js` and `model/push-calls.ts`.

## Local development

`npm run dev:api` proxies `/v1/ws/messaging` and `/v1/ws/voice` to the separate WS role on
port 8001 (`BACKEND_WS_URL`), while HTTP and the ticket route stay on the API on port 8000.
Run both roles: `gorbusha api` and `HTTP_PORT=8001 OPS_PORT=9102 gorbusha ws`.
