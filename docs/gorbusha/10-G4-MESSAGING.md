# G4 — messaging

**Goal:** suppliers and stores talk in one API-backed messenger, in real time.

**Depends on:** G0, G1 (counterparts). **Blocks:** G7 (support chat uses the conversation model).

## Delivered

1. **Domain and tables.** `conversations`, `messages`, `message_attachments`,
   `message_reactions`, `conversation_reads`, `conversation_pins`, `conversation_blocks` and
   `message_attachment_releases`. Both accounts are on every row, so row-level security
   admits a conversation to its store and supplier only. `last_seq` gives a gapless per-
   conversation order; isolation and trigger tests cover the tables.
2. **REST.** `GET/POST /v1/conversations`, detail, pin/hide, block/unblock, read, and
   `/messages` history, send, edit, delete, batch delete, react and pin. A send locks the
   conversation row, a retried `client_id` returns one message, a foreign conversation is
   404 and a blocked send is 403 `conversation_blocked`.
3. **Attachments.** A ready `message_attachment` upload or a File Manager file is held by
   files on the sender's storage, linked with a 15-minute signed URL, previewed when it is
   an image, and returned through `message_attachment_releases` right after a delete; the
   15-minute tick is the safety net. `POST /v1/me/uploads` accepts the new purpose (10 MiB).
4. **WebSocket.** `POST /v1/ws/tickets` issues a one-use 60-second ticket;
   `WS /v1/ws/messaging` takes `hello`, `subscribe`, `send`, `read`, `typing` and `ping`, and
   sends `hello`, `message`, `message.updated`, `message.deleted`, `read`, `typing`,
   `presence`, `conversation.pinned`, `error` and `pong`. Sending uses the same application
   service as REST; the message is persisted before it is published. Since ADR 0099 every
   frame goes to the Valkey topic of both accounts and a socket listens to its own account
   from `hello`, so a new or hidden conversation reaches the other side with its first
   message or call; `subscribe` only acknowledges. Typing and call frames are checked against
   the account. The client sends `ping` every 25 s, reconnects with backoff after any drop and
   fills the gap from REST `after_seq`.
5. **Presence and receipts.** An account's online key lives 90 seconds in Valkey, is
   published when its first socket opens or its last closes, and is refreshed by every
   frame. Read state is per person; the sender's bubble shows two checks after the other
   side reads.
6. **Frontend.** `features/messenger` is the one API-backed store with a WS client,
   optimistic sends and the existing composer (uploads, voice, video note, location,
   emoji). `features/store-messenger` and both demo chat lists are gone; `/store/messages`
   uses the same screen and `?chat=<counterpart account>` opens the conversation.

7. **At rest and visibility (ADR 0099).** Bodies and list previews are Fernet ciphertext in
   `messages.sealed_body` and `conversations.last_message_sealed`, opened by the application
   for both accounts, Leo and the data export; `MESSAGE_BODIES_SEALED` and the
   `messaging.seal_bodies` / `messaging.rotate_sealed` ticks move rows between forms and keys.
   A conversation is listed for both sides only after its first message; a hidden one returns
   with a newer message (`hidden_through_seq`).
8. **Cabinet (2026-12-14).** Search sits where the «Сообщения» title was; a failed send keeps
   its bubble with «retry» on the same `client_id`; files and photos show at once with upload
   progress; «печатает…» in the header and the list; older history loads on scrolling up and
   a button returns to the newest; one emoji alone is large, two or three medium, four or more
   plain text.

9. **Transcripts (2026-12-14).** «→A» beside a voice message or a video note asks
   `POST /v1/conversations/{id}/messages/{message_id}/transcript`. The first request
   downloads the file by its signed link, takes the sound out of a video note with `ffmpeg`
   (mono Opus), transcribes it with `MESSAGING_TRANSCRIBE_MODEL`
   (`openai/whisper-large-v3-turbo` on OpenRouter) through the AI port, keyed by the message,
   and keeps the text in the sealed body (`transcript`, `transcript_language`); both sides
   get it as `message.updated`, and later requests read it without another call.

## API surface

`GET/POST /v1/conversations`; `GET/PATCH /v1/conversations/{id}`; `POST/DELETE
/v1/conversations/{id}/block`; `POST /v1/conversations/{id}/read`;
`GET/POST /v1/conversations/{id}/messages`; `POST .../messages/delete`; `PATCH/DELETE
.../messages/{message_id}`; `POST .../{message_id}/react`; `POST .../{message_id}/pin`;
`GET .../{message_id}/attachments/{attachment_id}/download`; `POST /v1/ws/tickets`;
`WS /v1/ws/messaging`.

## Calls

A call is one-to-one WebRTC over the conversation socket. The caller sends `call.invite`
with an SDP offer, the peer answers with `call.answer`, and both exchange `call.ice`
candidates; `call.decline` and `call.end` close it. The server only relays these frames
to the conversation topic: it never sees media. WebRTC encrypts audio and video with
DTLS-SRTP between the two devices, including when a TURN relay forwards the ciphertext.

`VITE_STUN_URL` (default `stun:stun.l.google.com:19302`) and the optional
`VITE_TURN_URL` / `VITE_TURN_USERNAME` / `VITE_TURN_CREDENTIAL` configure NAT traversal.
Without TURN, strict networks cannot connect. The call UI mirrors Telegram: a dark
full-screen call, a large avatar for audio, remote video with a local preview, mute,
camera, hang up and an incoming accept/decline screen.

A finished call leaves one `call` service message in the thread: a normal call with its
duration, a declined call, or a missed call when the caller cancels or no one answers in
30 seconds. The chat list previews it and the unread counter includes it, so a missed call
is visible when the person returns. The call socket lives in the cabinet shell, not only
on Messages, so an incoming call rings on any supplier or store page. The caller hears a
425 Hz ringback while the call is outgoing; the callee hears a repeating two-note ring.

Since ADR 0099 both sides show the call's key: four emoji from SHA-256 of the two DTLS
fingerprints, sorted. A relay that swapped a fingerprint makes the two people see different
emoji, so comparing them aloud verifies the call is end to end. A blocked conversation cannot
be called, and an invite carries the caller's name for a conversation the callee has not
listed yet.

Scope: this is an in-app 1:1 call. Group calls remain on the LiveKit meetings slice.
Background ringing when the cabinet is closed, push wake-ups and group E2EE are not part of
it yet.

## Verified

- Backend: messaging domain, tables/RLS, reads, sends and retries, edit/delete/reactions/
  pins, attachments and releases, tickets, the socket between two real clients, typing,
  read receipts, presence and its TTL; composition, migrations and public routes.
- Frontend: 155 test files / 549 tests, React Doctor 100, typecheck and build.
- Browser, two accounts: the store opened the supplier from `/store/messages?chat=…`;
  both saw each other online, sent messages over the socket and saw the other side's
  messages without a reload.
- Socket latency on the local server over 30 sends: p50 ≈ 42 ms, p95 ≈ 53 ms (the promise
  is ≤ 1 s). The conversation kept its sequence order throughout.

## Deferred by design

- The local load run measured the configured `WS_SOCKETS_PER_PROCESS=250`: 250 sockets
  `hello`ed and held, 49 of the remaining 300 were refused with 1013 (one closed in the
  race); the production limit is the same process setting. A 1,000-socket run belongs to the
  staging load plan with the setting raised.
- Support conversations: the conversation kind exists; the support slice creates them in G7.
- File forwarding without re-upload and a 15-minute link refresh in the open sheet remain a
  later UI improvement; a message's signed link is refreshed by reopening it.
