# ADR 0127 — One key pass for every stored secret

- **Status:** accepted on 2026-12-24 with the owner's order to make a key change safe.
- **Amends:** [ADR 0099](0099-messenger-at-rest-encryption-and-verified-calls.md) point 4; the weekly key
  job of [ADR 0075](0075-connections-on-own-oauth-core-without-nango.md)'s slice.

## Context

`FERNET_KEY` encrypts secrets in nine tables. Two slices re-encrypted their own on a key change:
connectors its grants, messaging its message bodies. Conversation previews, mailbox passwords, the
Telegram bot's token and webhook secret, webhook endpoints' secrets, push subscriptions, AI provider
keys and the secrets of queued mail had no such job, and nothing said so. An operator who followed the
runbook and removed the old key would have lost them. `render-env.py` did not carry
`FERNET_KEYS_PREVIOUS` to the host either, so the old key would have been gone at the first step.

The key was changed in production on 2026-12-24 with a one-off script that covered every column.

## Decision

1. **A sealed column is declared on the model**: `sealed_column(RowOwner(...))` in
   `core/crypto/sealed_columns.py`. `RowOwner` names the columns row-level security checks on a write.
   No other list exists, so a new sealed column is covered the moment it is declared.
2. **One pass in core** (`core/crypto/reencryption.py`) walks every sealed table. It leaves a ciphertext
   the active key opens, re-encrypts one an old key opens, and counts, without touching it, one no key
   opens. It finds rows by a read-only sweep and writes them in their owner's scope; a write replaces
   only the exact ciphertext it read, so a secret changed meanwhile is never overwritten.
3. **It runs weekly** (`crypto.renew_secrets`) **and on demand** (`gorbusha secrets renew`), whose exit
   code 0 is the only permission to remove an old key.
4. **One monitor**, `SecretUndecryptable` over `gorbusha_undecryptable_secrets{table}`, replaces the
   connectors' own.
5. **Tests keep it complete.** A binary column is either sealed or on a short list of hashes, and every
   sealed table must have a row in the test that changes the key.

## Consequences

- The jobs `connectors.rotate_keys` and `messaging.rotate_sealed` and the metric
  `gorbusha_connectors_undecryptable_secrets` are gone.
- The weekly pass decrypts every stored secret, the messenger's bodies included, on the `bulk` queue.
- A ciphertext kept in a text or JSON column would escape the test: secrets go into binary columns.
- Keys derived from `FERNET_KEY` (the Decision Layer's state hashes, the memory block's boundary) change
  with it. Both already allow for that.
