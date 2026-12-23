# ADR 0095 — Accounts are opened by the admin; every sign-in passes Turnstile

- **Status:** accepted by the owner on 2026-12-11. Supersedes the self-service parts of
  [ADR 0045](0045-identity-sessions-registration-and-deletion.md) (registration, password reset,
  the captcha after failures), [ADR 0048](0048-web-sign-in-by-email-code.md) (sign-in by an emailed code
  and through Yandex, VK, Google and GitHub) and extends [ADR 0085](0085-operator-created-suppliers.md)
  from suppliers to stores.
- **Amended by:** [ADR 0123](0123-stores-pay-in-cash-and-access-follows-the-account.md): a waiting store pays the
  platform's owner in cash, not in the cabinet.
- **Context documents:** [ARCHITECTURE.md](../design/ARCHITECTURE.md) §5, §11;
  [identity plan](../plan/slices/identity.md).

## Context

Gorbusha is a closed B2B platform: four suppliers and about two hundred stores, each under a
contract. The owner decided that nobody registers on their own and that a forgotten password is
not reset by email: the admin opens every account and hands its login over. The cabinet still
carried the consumer flows of the draft — registration with an INN lookup, an emailed sign-in code
that also opened accounts, four social providers and a reset link. Each was a public way into the
platform and a separate attack surface.

## Decision

1. **The admin opens every account** (`POST /v1/admin/accounts`): a supplier or a store, with an
   email login, a password and the company. A supplier opens active. A store opens active or
   awaiting its payment, which the platform's owner takes in cash; the admin chooses, and opens the
   waiting account by confirming the payment (ADR 0123). The opening is one audit event (`account_opened`).
2. **The admin assigns a new password** (`POST /v1/admin/users/{id}/password`) instead of a reset
   link; every session of the person ends, and the action is one audit event (`password_assigned`).
   A signed-in person still changes their own password with the current one.
3. **Removed entirely:** registration and its INN lookup (DaData), sign-in by an emailed code,
   sign-in through Yandex, VK, Google and GitHub, the reset link, their tables
   (`pending_registrations`, `user_identities`, `password_reset_tokens`), mails, settings, routes,
   the edge's Yandex token page and the providers' CSP origins.
4. **Deleting one's own account** needs a sign-in in the last 15 minutes or the account's password
   in the same request; the emailed code is gone.
5. **Every sign-in passes Cloudflare Turnstile**, the cabinet's and the admin's, for every client:
   - the widget stands above the «Войти» button with its form's `action` (`sign_in`,
     `admin_sign_in`); the secret stays on the server;
   - the server verifies the token with Siteverify before the password is checked and refuses
     with 400 `captcha_failed` when the token is missing, invalid, from another form or another
     hostname, or when Cloudflare cannot be asked (fail closed);
   - a token opens one sign-in: its hash is claimed in Valkey before Siteverify and kept six
     minutes, so a replay is refused without a call; without Valkey the captcha fails;
   - the counter of failed sign-ins that brought the captcha after three failures is removed.
   The shipped native Windows client of the draft signs in without a token and no longer signs
   in; the owner accepted this (nfr-12 does not apply to a client Gorbusha does not use).
6. **The admin names the account's mailbox** on the platform's domain (`TIMEWEB_MAIL_DOMAIN`,
   `gorbusha.tech`; amended 2026-12-11):
   - the form takes the part before «@» (2–40 characters, Latin letters, digits, «.», «_», «-»);
     left empty, the name comes from the company's slug as before;
   - before anything is written the mail slice vets the name: its shape (422
     `mailbox_invalid`), a reserved name such as `postmaster` (422 `mailbox_reserved`), an
     existing mailbox in Timeweb (409 `mailbox_taken`); when Timeweb cannot be asked the form is
     refused with 503 `mailbox_provider_unavailable`, since the admin asked for that mailbox;
   - after the account is committed, Timeweb's API (`https://api.timeweb.cloud`, `/api/v2/mail`)
     creates the mailbox with a generated, encrypted password and the platform proves it opens
     IMAP and SMTP; the answer to the admin carries the address, `ready` or `failed` and the
     reason, and a mail failure never undoes the account (`POST /v1/mail/mailbox/retry` asks
     again).
7. **The admin deletes an account at once** (`DELETE /v1/admin/users/{id}`, amended
   2026-12-11): no 7-day window and no email. One transaction moves the person to `deleting`,
   ends every session, writes the erasure saga's row already `erasing` and the audit event
   `account_deleted`; the erasure task is queued right after, and the 30-second sweep picks the
   row up if it was not. The account leaves the admin's list at once; its data is erased owner
   by owner as in ID-D5.

## Consequences

- The only public way into the platform is a sign-in form behind Turnstile.
- The operator's workload grows by one form per new account and per forgotten password; at the
  reference scale (≈ 200 stores) that is a few actions a month.
- Turnstile must be configured outside development: the gate already refuses to start without
  its secret, and the cabinet without a site key shows that the check is unavailable instead of
  an open form.
