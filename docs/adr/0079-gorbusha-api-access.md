# ADR 0079 — Gorbusha API access and open platform

- **Status:** proposed; needs the owner's confirmation (GB-D5, GB-D6 in [06-DECISIONS.md](../gorbusha/06-DECISIONS.md)).
- **Packages:** `api_access`, `catalog`, `orders`, `sales`, `accounts`, `support`, `core`.
- **Context documents:** [functional map](../gorbusha/01-FUNCTIONAL_MAP.md) §3.1, §4.6; [target architecture](../gorbusha/03-ARCHITECTURE.md) §6.7, §7.5, §9.7–§9.8; [API contracts](../gorbusha/04-API_CONTRACTS.md) §17.

## Context

The API access screen is a full product: keys with scopes, a request log, signed webhooks, a Telegram bot and a
playground. It currently runs against a sample API in `features/api-access/mocks/`. The documented contract
uses the old product name in its webhook headers (`X-Gorbusha-*`), lets any member open the section, and has no
sales scope. There are no external consumers yet.

## Decision

1. **An API key belongs to exactly one account**, has high entropy, is stored only as a hash, is listed by a
   visible prefix, and its secret is returned once. A revoked key fails at once.
2. **Scopes** are `catalog:read`, `prices:read|write`, `stock:read|write`, `orders:read|write`,
   `suppliers:read` (store), `stores:read` (supplier), `sales:read|write`, `webhooks:manage`,
   `telegram:manage`. A scope outside the account kind is rejected at creation.
3. **Rate limits** are 60/300/600/3000 requests/minute per key, enforced by GCRA in Valkey, with
   `429 rate_limited` and `Retry-After`.
4. **Key, webhook and Telegram management require the `team` permission** (recommended: head only). A buyer or
   analyst cannot issue a full-access key.
5. **The account in `/v1/api-access/{account}` is a check**, resolved from the session; a foreign account is
   rejected. It is never a grant.
6. **The open API is versioned** under `/v1/open`, with cursor pagination, `Idempotency-Key` on retryable
   writes, the same error envelope, and a minimal external projection (no cost, markup or internal ids).
7. **Webhooks** are signed with `HMAC-SHA256(secret, "<t>.<body>")` and the headers `X-Gorbusha-Event`,
   `X-Gorbusha-Delivery`, `X-Gorbusha-Signature`; three attempts with backoff; delivery history; HTTPS only;
   SSRF guard. The old `X-Gorbusha-*` names are not kept because there are no external consumers.
8. **Request logs** are recorded per call (key, method, path, status, duration, error, request id, IP),
   partitioned and retained 90 days; they survive key deletion for audit.
9. **The Telegram bot** is a channel over the same API: an encrypted token, a chat id, events, webhook or
   polling mode, pause/disconnect; the bot token is never logged.
10. **The playground** executes a safe request as a key and writes the same log; it does not bypass scopes or
    rate limits.

## Consequences

- A public external contract with stability, documentation and versioning obligations.
- New tables and partitions; outbox-driven deliveries; a worker path.
- The Settings › API section becomes permission-aware; the frontend docs and mock API are replaced.
- Sales ingestion gets its scopes and endpoints; the store's bot can record sales.
- SSRF, token encryption, rate limits and log retention are security-critical and must be tested.

## Alternatives Considered

- **Any member can manage keys.** A buyer could issue a full-access key; rejected.
- **Keep `X-Gorbusha-*`.** Brand mismatch; no consumers to protect; rejected.
- **Unscoped keys.** Violates least privilege; rejected.
- **Unlimited rate limits.** A single key can starve the platform; rejected.
- **Webhook delivery from the API process.** Blocks requests and loses retries under load; a worker is required.

## Revisit When

- A partner needs OAuth 2.0 client credentials instead of keys → add a grant type, keep the scope model.
- A key needs access to several accounts → a partner principal model, not a shared key.
- Webhook volume grows → per-account concurrency limits and a dedicated queue.
