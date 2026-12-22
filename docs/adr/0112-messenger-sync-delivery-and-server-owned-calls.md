# ADR 0112 — Messenger: revisions, delivery receipts and calls the server owns

- **Status:** proposed on 2026-12-21 with the implementation; awaits the owner's acceptance.
- **Builds on:** [ADR 0099](0099-messenger-at-rest-encryption-and-verified-calls.md) (calls end
  to end, messages encrypted at rest — unchanged), [ADR 0107](0107-pwa-and-web-push-notifications.md)
  (Web Push), [ADR 0072](0072-meetings-slice.md) (LiveKit and its TURN).
- **Context documents:** [G4 messaging](../gorbusha/10-G4-MESSAGING.md), [PWA](../pwa.md).

## Context

A review of the messenger found defects that no change of the interface could hide:

- After a reconnect the client read only messages newer than its last `seq`. Edits, reactions
  and deletions made while it was away stayed invisible until a reload.
- There was no "delivered" state, and a message that failed to send lived only in memory.
- Two browsers decided the fate of a call between themselves. Two devices could both answer; a
  closed tab left a call with no record or with two; a call reached only an open cabinet.
- Calls had a public STUN server and no TURN: behind a strict NAT they never connected. A
  change of network ended the conversation.
- The key emoji hashed only the two DTLS fingerprints, so a relay could search in advance for a
  certificate whose emoji match: 24 bits is within reach of a brute force.

## Decision

1. **Revisions.** `conversations.revision` counts every change of a conversation's messages and
   each message keeps the revision of its last change. `GET /v1/conversations/{id}/messages/changes?after_revision=N`
   answers the messages to replace and the ids to remove. A batch delete is one revision and a
   page never splits it. Socket frames carry the revision: the next number is applied, a gap is
   read from the feed. A client more than five pages behind takes the newest history page.
2. **Delivery.** `conversation_reads.last_delivered_seq` moves when a device receives a message,
   `last_read_seq` when the message is on the screen. Both only grow; a repeated receipt writes
   nothing and is not published.
3. **Send queue.** The client keeps unsent text on the device, sends it in order and repeats it
   with the same `client_id`, which the server already deduplicates.
4. **The server owns a call.** `conversation_calls` holds one row per call and every transition is
   made under its lock: the first device to answer wins (`call_taken` for the second), a call
   ends once with one outcome, and two people calling each other at once get one call
   (`call_crossed`). Ringing lasts 60 seconds. A side confirms the call every 20 seconds and a
   call silent for 90 is closed by the `messaging.sweep_calls` tick, which also writes a service
   message left unwritten by a process that died. Rows are kept 30 days.
5. **A call reaches a closed cabinet.** Messaging calls the `call_alerts` port, notifications
   queues one push per device with the phases `ringing`, `missed` and `over` under one tag and
   an expiry, so a ring is never delivered after it stopped. The invitation and its ICE
   candidates wait in Valkey for the device that opens from the push. `calls` is a separate
   notification switch.
6. **Declining from the card goes through a window of the cabinet.** The access token lives in a
   window's memory, and refreshing it from the service worker would race the window's session
   rotation. The worker asks an open window; without one it opens the cabinet, which declines.
7. **The relay is LiveKit's embedded TURN.** `GET /v1/calls/ice-servers` issues a one-hour
   credential through the `meetings.relay_servers` port; `LIVEKIT_TURN_HOST` turns it on. Only
   ciphertext passes through. No other STUN or TURN provider is used and the `VITE_STUN_URL` and
   `VITE_TURN_*` build variables are gone. LiveKit has no API for such credentials, so the
   scheme is computed as its pinned version does, and a test fails when the image changes.
8. **The key resists a prepared substitution.** The caller commits to a random number in the
   invitation, the callee answers with its own, then the caller reveals the first over the
   call's data channel. The emoji are derived from both fingerprints and both numbers, so a
   relay has one guess in 2^24. A broken commitment ends the call.
9. **Losing the network does not end a call.** The caller restarts ICE after 2 seconds, then every
   5; the call is given up after 30.

## Rejected

- **End-to-end encryption of messages** — the owner chose otherwise in ADR 0099.
- **Calls through a LiveKit room.** The SFU would hold media in the clear unless a second
  encryption layer were added, and every call would load the one host.
- **A separate TURN server.** It would cover one more case (below) at the price of another public
  service; that is the owner's decision.

## Consequences

- One additive migration of messaging and one of notifications; downgrade loses only the new
  state. The migrations run before the new `api`, `ws` and workers.
- Production must render `LIVEKIT_TURN_HOST` (`render-env.py` does it from the TURN name);
  without it calls connect only where the two browsers can reach each other directly.
- When **both** sides block UDP a call does not connect: LiveKit's TURN does not relay to its
  own relay addresses. One such side is covered by TURN over TLS on 443.
- An upgrade of LiveKit must check the credential scheme (`tests/features/meetings/test_turn_access.py`).
- Comparing the emoji aloud is what proves the call is end to end; the encryption itself does
  not depend on it.
- A client of the previous version keeps working: new frame fields are additive, and a call with
  it simply shows no key.
