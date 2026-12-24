# ADR 0099 — Messenger: bodies encrypted at rest, verified calls, account topics

- **Status:** accepted by the owner on 2026-12-14 (the encryption model was chosen in the
  session that built it: "calls end to end, messages encrypted on the server").
- **Context documents:** [ARCHITECTURE.md](../design/ARCHITECTURE.md) §6, §9;
  [G4 messaging](../gorbusha/10-G4-MESSAGING.md);
  [ADR 0098](0098-leo-operational-assistant.md) (Leo reads and writes messenger messages).

## Context

The owner asked for the messenger to reach Telegram's level, including real end-to-end
encryption of correspondence and of audio and video calls. Three models were weighed:

1. end-to-end encryption of every chat;
2. Telegram's split: server chats plus opt-in secret chats;
3. calls end to end, messages encrypted at rest on the server.

End-to-end encryption of messages would take messages away from Leo (ADR 0098 LO-D2 lets Leo
read and answer them), from the list preview and search, and from a new device without a key
transfer; an account is a company whose staff share a conversation from many devices. The
owner chose model 3.

The same review found that live delivery depended on the client subscribing to each known
conversation: the first message of a new conversation, a call in it, or a message in a chat
the other side had hidden never reached the other side until a reload. The client also sent
no heartbeat, so the gateway closed every idle socket after 75 seconds and nothing reopened it.

## Decision

1. **Calls are end to end and verifiable.** Media stays one-to-one WebRTC, encrypted with
   DTLS-SRTP between the two browsers; the server relays only SDP and ICE. Both sides hash the
   two DTLS fingerprints (sorted) with SHA-256 and show four emoji from a 64-emoji list. A
   relay that swapped a fingerprint to sit in the middle makes the two people see different
   emoji. The call screen no longer claims encryption it cannot show: it shows the key.
2. **Message bodies and list previews are encrypted at rest** with the platform's Fernet ring
   (`FERNET_KEY`, `FERNET_KEYS_PREVIOUS`): `messages.sealed_body` and
   `conversations.last_message_sealed` hold the ciphertext, the plain columns hold `{}` and
   `''`. This is not end-to-end encryption: the application decrypts for the two accounts, for
   Leo and for the person's data export. It protects backups, replicas, database dumps and
   anyone reading tables without the key.
3. **`MESSAGE_BODIES_SEALED`** (default `true`) switches new writes; the `messaging.seal_bodies`
   tick (every 5 minutes, bounded per run) moves stored rows to the configured form. Rolling
   back to a release that cannot read ciphertext is: set `false`, wait for the tick to open
   every row, then deploy; the migration's downgrade refuses while a sealed row remains. A row
   no key opens is logged and never overwritten.
4. **Rotation.** Core's key pass renews sealed bodies and previews with every other secret of the
   platform (amended by [ADR 0127](0127-one-key-pass-for-every-stored-secret.md); the
   `messaging.rotate_sealed` tick, which missed the previews, is gone).
5. **Account topics.** Every frame of a conversation goes to the Valkey topic of both its
   accounts; a socket listens to its own account's topic from `hello`. A socket needs one
   subscription, a new or hidden conversation reaches the other side with its first message or
   call, and presence is published once per counterpart. `subscribe` stays for older clients
   and only acknowledges. Typing and call frames now check the conversation belongs to the
   account; a blocked conversation cannot be called.
6. **A chat appears with its first message.** Opening a chat creates the row (so a retried
   open returns it) but the list shows only conversations with at least one message, for both
   sides. Hiding a chat records the last sequence it was hidden at
   (`conversation_pins.hidden_through_seq`); a newer message shows it again.
7. **The client keeps its socket.** A 25-second heartbeat, reconnects with capped exponential
   backoff and jitter on any drop it did not ask for, sooner when the network or the tab
   returns; after a reconnect it re-reads the list and fills the open chat after its last
   `seq`. A failed send keeps its bubble with «retry», which repeats the same `client_id`.

## Consequences

- Leo, search by name, the list preview and data export keep working; a database dump no longer
  shows correspondence.
- Losing the Fernet key loses the messenger's text, as it already loses connector tokens; the
  key is backed up with the other production secrets.
- Each message costs one Fernet encryption (microseconds) and two publishes instead of one.
- End-to-end encrypted messages (secret chats) remain possible later as an opt-in conversation
  kind; they would be invisible to Leo by design.
- Russian rules for organisers of information distribution may require key disclosure for
  end-to-end encryption; the owner checks this with a lawyer before any end-to-end message mode.
