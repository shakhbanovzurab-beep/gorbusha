# messaging

Store–supplier conversations in real time (G4). This slice owns `conversations`, `messages`,
`message_attachments`, `message_reactions`, `conversation_reads`, `conversation_pins`,
`conversation_blocks`, `conversation_calls` and the queue of held objects left by deleted attachments.

## Model

A conversation names both accounts — the store and the supplier — and the names they had when
it opened. Every child carries the same pair, so row-level security admits a row to those two
accounts and to nobody else; the application writes only rows of its own account.

`conversations.last_seq` is the conversation's gapless counter: a send locks the conversation
row, takes the next number and appends the message in the same transaction. A retried send is
recognised by `(conversation_id, sender_user_id, client_id)` and returns the message it made.

## Content

`text` (≤ 10 000 characters), `image`, `video`, `document`, `audio`, `video_note` and
`location`. Files are uploads files holds for the message, so their bytes count in the sender's
storage. An author edits the text of their own message for one hour; a delete is soft and hides
the message from both sides.

## Steps

G4.2 adds `GET/POST /v1/conversations`, their detail, pin/hide, block and read routes, and
`/v1/conversations/{id}/messages` with history, send, edit, delete, reactions and message pins.
A send takes the conversation's row lock, so two senders get consecutive numbers; a retried
`client_id` returns the message it already made. Read state is per person, and the sender sees
a receipt when the other account reads.

G4.3 sends files: `message_attachment` uploads or File Manager files are held by files on the
sender's storage, attached to the message with a 15-minute signed link, and previewed when
they are images. Deleting a message returns its objects through `message_attachment_releases`
right after the commit, with a 15-minute tick as the safety net.

G4.4 adds `POST /v1/ws/tickets` (one-use, 60 seconds) and `WS /v1/ws/messaging`. The socket
subscribes to a conversation's Valkey topic after checking the account is a participant;
`send` goes through the same service as REST, which publishes the stored message to the
topic, while `read` and `typing` publish their frames. Presence is a Valkey key with a TTL,
published to the account's conversations when its first socket opens or its last one closes;
the 90-second TTL covers a process that dies without saying goodbye. Read state is per person:
`POST /v1/conversations/{id}/read` and the socket's `read` frame both publish the receipt, and
the sender's own message carries two checks after it. REST history after the last `seq` fills
a reconnect's gap.

G4.6 makes `features/messenger` the one API-backed frontend store with the socket client and
optimistic sends; the store route uses the same screen and the second demo store is gone.

## Revisions, receipts and calls (ADR 0112)

`conversations.revision` grows with every change of the conversation's messages and is stamped on
the message; `GET .../messages/changes?after_revision=N` (`application/message_changes.py`) is how
a client that was away learns of edits, reactions and deletions. `application/receipts.py` moves a
person's `last_delivered_seq` and `last_read_seq` forward only, and a repeat writes nothing.

`application/call_registry.py` decides a call's fate under a lock of its `conversation_calls` row;
`application/calls.py` tells the sockets, the thread and the `call_alerts` port, which
notifications binds to push. `infrastructure/call_signals.py` keeps the invitation and its ICE
candidates in Valkey while the call rings. `messaging.sweep_calls` runs every 5 seconds when a
call is due, `messaging.purge_calls` daily. `GET /v1/calls/ice-servers` hands out the relay that
meetings owns (`meetings.relay_servers`). The decision and its limits:
[ADR 0112](../../../../../docs/adr/0112-messenger-sync-delivery-and-server-owned-calls.md).
