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
   fills the gap from REST (since ADR 0112 by revision, item 10).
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
   `messaging.seal_bodies` tick moves rows between forms; core's key pass (ADR 0127) changes keys.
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

10. **Synchronisation, delivery and the send queue (ADR 0112, 2026-12-21).** Every change of a
    message has a revision, and `GET .../messages/changes?after_revision=N` returns what a client
    missed: new, edited, reacted-to and deleted messages. One check means stored, two grey ones
    delivered to a device, two blue ones read. Unsent text is kept in IndexedDB, survives a closed
    tab and leaves in order when the connection returns. The composer edits and replies in place,
    previews files before sending, and holds, locks, cancels and reviews a recording; a double press
    of the record button switches voice and video. Messages are selected, forwarded and deleted in
    groups.

11. **Deleting and locations (ADR 0113, 2026-12-22).** Any message, a call's line included, can be
    deleted: the account's own from both sides or only from its view, the other side's only from its
    view (`message_removals`). A location is the device's or a point chosen on the map, drawn in the
    colours of the theme.

## API surface

`GET/POST /v1/conversations`; `GET/PATCH /v1/conversations/{id}`; `POST/DELETE
/v1/conversations/{id}/block`; `POST /v1/conversations/{id}/read`;
`GET/POST /v1/conversations/{id}/messages`; `GET .../messages/changes`; `POST .../messages/delete`; `PATCH/DELETE
.../messages/{message_id}`; `POST .../{message_id}/react`; `POST .../{message_id}/pin`;
`GET .../{message_id}/attachments/{attachment_id}/download`; `GET /v1/calls/ice-servers`;
`POST /v1/ws/tickets`; `WS /v1/ws/messaging`.

## Calls

A call is one-to-one WebRTC; the server never sees media. Signalling goes over the messenger's
socket: `call.invite` with the SDP offer, `call.answer`, `call.ice`, `call.restart` and
`call.restarted` after a change of network, `call.alive`, `call.decline`, `call.end`, and
`call.refused` to the sender of a frame the server did not accept.

Since [ADR 0112](../adr/0112-messenger-sync-delivery-and-server-owned-calls.md) the server owns
the call itself, in `conversation_calls`:

- the first device to answer wins, the others stop ringing (`call_taken`); two people calling
  each other at once get one call (`call_crossed`); the account in another call is `call_busy`;
- ringing lasts 60 s, an active call with no `call.alive` for 90 s is closed by
  `messaging.sweep_calls` (every 5 s), and every call leaves exactly one service message —
  ended with its duration, declined or missed;
- a device that connects while the call rings receives the invitation and its ICE candidates
  from Valkey, so opening the cabinet from a push reaches the ringing call;
- a push (`calls` switch) rings on devices with no cabinet open, turns into a missed call or is
  removed when the call is answered elsewhere ([PWA](../pwa.md#calls)).

**NAT.** `GET /v1/calls/ice-servers` gives STUN and TURN of the platform's LiveKit with a one-hour
credential (`LIVEKIT_TURN_HOST`; empty — direct connections only). TURN over TLS on 443 covers a
network that blocks UDP on one side; blocked on both sides the call does not connect.

**The key.** Media is encrypted with DTLS-SRTP between the two browsers, TURN forwards ciphertext.
Both sides show four emoji derived from the two DTLS fingerprints and two random numbers, the
caller's committed to in the invitation and revealed only after the answer. Comparing them aloud
proves nobody stands in between.

**Quality.** The caller restarts ICE when the connection drops (after 2 s, then every 5 s, for
30 s). An audio call becomes a video call without a new ring. The call goes on while the person
works in other sections, and a weak connection is shown.

**Own camera.** It keeps the frame's shape and starts at the bottom right, clear of the name, the
emoji key and the buttons. It is dragged by mouse or finger, or moved with the arrow keys, to any
place on the screen; the place holds after a rotation, minimising and in the next call until the
page is reloaded. The call's buttons always stay above it.

**Reactions.** They sit inside the message's bubble, at its foot beside the time. A message drawn
without a bubble — a photo or video with no caption, a video note, a place, large emoji — gets one
while it has a reaction.

Group calls remain on the LiveKit meetings slice and are not end-to-end encrypted.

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
- File forwarding without re-upload remains a later improvement; text is forwarded. An expired
  signed link is refreshed when the file is opened or played.
