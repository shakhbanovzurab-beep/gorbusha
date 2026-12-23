# Runbook — operations

Short procedures for the events the owner handles without a deploy. Commands run as root on
the host unless noted; the plane is `/srv/gorbusha` ([staging.md](staging.md)).

## Account onboarding and moderation

Phase 1: the operator creates accounts and invites people; there is no public registration.

1. Create the account (kind `supplier|store`) in the admin panel with the owner's e-mail and a
   password, and hand both over ([ADR 0095](../adr/0095-accounts-opened-by-the-admin.md)).
2. For a store that has not paid yet, switch «Ожидает оплаты» on: the account starts `pending`,
   and its owner sees after signing in that the account awaits payment.
3. Take the payment in cash, then press «Оплата получена» in the account's card or in its row's
   menu: the account becomes `active` at once
   ([ADR 0123](../adr/0123-stores-pay-in-cash-and-access-follows-the-account.md)).
4. Pause (`paused`) stops trading and hides the account from the market; block/freeze
   (`frozen`) also ends the person's sessions for that account. The person's other account is
   unaffected. Every action writes the account audit row with its reason code.
5. A frozen account's members see `account_blocked`; the operator sees the reason in the
   admin card. Return it with **unblock**.

## Price list import failed

The price list shows `failed` with an error code. Open the list: bad rows name their line and
column. Fix the file (encoding, header, decimal comma, missing price) and upload it again;
the importer replaces the list's offers atomically. A corrupt file never leaves half a
catalogue. If the parser itself is wrong, attach the file to a support ticket and do not
edit production rows by hand.

## Webhook deliveries failing

An endpoint's failure count grows in Settings › API. Open the delivery history: status,
attempts, response code. Common causes: the receiver is down, it rejects the signature, or
the URL resolves to a private address and is refused. The endpoint retries with backoff and
keeps the event history; after the fix, a test delivery proves it. Do not disable the
signature check on the receiver.

## Payment reconciliation

1. Export the provider's statement for the period.
2. Compare it with Admin › Billing transactions by provider id, amount, currency and status.
3. A payment without a transaction: create it from the provider's webhook/replay, never by
   editing an existing row. A transaction without a payment: mark it failed only after the
   provider confirms no capture.
4. Refunds go through the admin action, which calls the provider and records the result; a
   repeated refund is idempotent by transaction and amount.
5. Record the reconciliation date, the difference and the resolution in the finance log.

## Key compromise

See [security-review.md](security-review.md#key-compromise). Revoke first, then rotate
provider credentials, then release the rendered environment.

## Data deletion request

The identity deletion saga runs after the person's window. If a table remains, the
`remains` check names it; open the owner's handler and fix the path with a test. Never delete
by hand outside the saga: kept-by-law rows are anonymised, not removed.

## Incident response

**Severity.** P0: marketplace down or data loss. P1: one home down, payments/support broken,
security incident. P2: degraded non-critical flow. P3: cosmetic.

**First 15 minutes**

1. Declare the incident in the owner's channel with severity, start time and affected homes.
2. Check `/readyz` and `/metrics` on every role, the edge, and the provider status pages.
3. Stop the bleeding: roll back the release, drain the affected role, block the key/account,
   or restore the home — whichever removes the cause without widening it.
4. Write down every action with its time; do not edit production data ad hoc.

**Communication.** The owner updates support and, if people are affected, the status page.
No personal data or secrets in the update.

**Recovery.** Use the specific runbook ([staging.md](staging.md),
[backup-restore.md](backup-restore.md), [alerts.md](alerts.md)). Confirm with
`scripts/smoke/cutover.sh`, then watch the dashboards for one hour.

**After.** A blameless review within 48 hours: timeline, cause, detection, impact, what
prevented a worse outcome, actions with owners and dates. A P0/P1 opens a code or runbook
change before the incident is closed.

## First week after launch

Watch daily: sign-in failures, API p95 by home, order create failures, queue oldest age,
outbox lag, webhook failure rate, support first response, analytics drift, database size and
connections, payment mismatches. The owner reviews the week against the SLOs and records the
next bottleneck in the G10 log.
