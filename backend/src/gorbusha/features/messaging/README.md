# messaging

Store–supplier conversations in real time (G4). This slice owns `conversations`, `messages`,
`message_attachments`, `message_reactions`, `conversation_reads`, `conversation_pins`,
`conversation_blocks` and the queue of held objects left by deleted attachments.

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
a receipt when the other account reads. Attachments, the WebSocket and the API-backed frontend
follow as their own commits.
