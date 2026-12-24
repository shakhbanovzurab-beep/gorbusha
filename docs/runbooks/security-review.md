# Runbook — security review before cutover

The automated part runs in CI on every push; the manual part is the owner's sign-off before
the production cutover. A failure is fixed, not waived.

## Automated checks

| Area | Check | Where |
|---|---|---|
| Tenant isolation | every shareable resource and every account table has an isolation test | `backend/tests/architecture`, `tests/features/*/test_tables.py`, `tests/support/isolation.py` |
| Account policy | a foreign account reads and writes nothing | `tests/features/*/test_tables.py`, `tests/features/workspaces` |
| API keys | hashing, prefix lookup, constant-time compare, revoke, expiry, scopes | `tests/features/api_access` |
| Webhooks | HMAC vectors, replay timestamp, redirect refusal, private/link-local SSRF, DNS re-resolution | `tests/features/api_access` |
| SQL console | read-only transaction, allowlisted view/columns, no functions/joins | `tests/features/catalog` |
| Rate limits | per-key GCRA, 429 + `Retry-After`, API and sign-in limits | `tests/features/api_access`, identity tests |
| Secrets in git | tracked `.env` files refused; high-signal key/token scan | `scripts/ci/check_repository.py`, `scripts/ci/check_secrets.py` |
| Dependencies | Python advisories | `pip-audit` in CI |
| Static analysis | default Semgrep rules | CI `semgrep` job |
| Logs and traces | no secret, token, e-mail body, message text or file content | `tests/core/observability` |

## Manual checklist

- [ ] **Tenant matrix:** with two stores and two suppliers, try every read route with the
      other account's ids; all answer 404/403 and no field leaks. Include orders, sales,
      support, calendar, files, tasks, meetings and notes.
- [ ] **API keys:** create a key with each scope; call outside the scope (403); revoke and
      retry (403 `revoked_api_key`); set a 1/minute plan and exceed it (429, `Retry-After`);
      inspect the request log: no secret, no body, no token.
- [ ] **Webhooks:** sign a delivery and verify it; replay an old timestamp (refused); point
      an endpoint at `127.0.0.1`, `169.254.169.254`, a private host and a redirect (all
      refused); stop the receiver and observe the retry schedule and failure count.
- [ ] **SSRF/DNS:** a hostname that resolves to a public address and then re-resolves to a
      private one is refused at the second check.
- [ ] **SQL console:** `SELECT`, functions, joins, writes and comments outside the grammar
      are refused; the transaction is read-only; another account's rows are absent.
- [ ] **File uploads:** a file over the purpose cap, with a lying content type and with a
      path-traversal name is refused; a presigned URL expires; a deleted file's URL stops
      working.
- [ ] **Admin:** without the admin cookie every `/v1/admin/*` is 401; the cookie is HttpOnly,
      SameSite=Strict, path `/v1/admin`; block/unblock is audited with a reason code.
- [ ] **Secret scan:** `python3 scripts/ci/check_secrets.py` is clean; `gitleaks detect`
      (or the provider's scanner) is clean on the release commit.
- [ ] **Dependencies:** record the `pip-audit` and `npm audit --omit=dev` output; high and
      critical advisories have a fix or a dated exception signed by the owner.
- [ ] **TLS:** `ssllabs`/`testssl.sh` grade A or better; HSTS without subdomains; no TLS 1.0
      or 1.1; the certificate renews by timer.
- [ ] **Backups:** the restore rehearsal in [backup-restore.md](backup-restore.md) passed.

## Key compromise

1. Revoke the key in Settings › API or the admin session; the request log keeps the audit
   trail, never the secret.
2. Rotate the webhook signing secret and the Telegram token if they may have leaked; both
   are encrypted at rest and shown once.
3. Rotate deploy, database and provider credentials in `/root/gorbusha/.env`, render the
   environment and release. `FERNET_KEY` is never replaced in one step: follow
   [Change the encryption key](staging.md#change-the-encryption-key).
4. Search logs/traces for the key prefix (never the secret); record the window and the
   actions in the incident.

## Known exceptions at G10

The frontend dependency audit reports high advisories in transitive dev tooling (`undici`,
`zod` copies under `shadcn`). They are not in the production bundle; the owner records the
fix plan and the date. A new high/critical advisory in a runtime dependency blocks release.
