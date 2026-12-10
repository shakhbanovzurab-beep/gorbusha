# Runbook — production cutover

The go/no-go checklist and the first production transaction. Nothing here runs until the
owner names the window, the host and the people.

## Preconditions

- [ ] G0-G9 accepted; the release commit is green in CI and deployed to staging.
- [ ] Production host, two managed PostgreSQL homes (RU/EU), buckets, Valkey, cache, LiveKit
      and TURN addresses, domains and certificates are ready.
- [ ] `/root/gorbusha/.env` holds the production secrets (never in git); `render-env.py`
      rendered `/srv/gorbusha`.
- [ ] Migrations run on a copy of the production schema; `gorbusha migrate current` matches
      the release.
- [ ] Backup/PITR is on for both homes; a restore rehearsal passed
      ([backup-restore.md](backup-restore.md)).
- [ ] The security checklist is signed ([security-review.md](security-review.md)).
- [ ] The load numbers are recorded and within the targets
      ([16-G10-PRODUCTION.md](../gorbusha/16-G10-PRODUCTION.md)).
- [ ] The admin account exists; the operator can sign in; the support address and Telegram
      monitoring chat are set.
- [ ] The rollback release is known (`releases/previous.env`) and `release.sh rollback` was
      rehearsed on staging.

## Data import

1. Take a fresh backup/PITR marker immediately before the import.
2. Import suppliers, stores, accounts, memberships and catalogue through the supported
   scripts/API, not by hand. Price lists go through the importer; orders and sales only if
   the owner supplies a migration mapping.
3. Run the analytics rebuild for the imported days and the support/calendar seeds if any.
4. Verify counts and FK integrity against the source; run the smoke script read-only.
5. Freeze writes for the cutover window; announce it before it starts.

## Smoke on staging

```bash
CUTOVER_BASE_URL=https://staging.example \
CUTOVER_TOKEN=... CUTOVER_ROLE=store \
scripts/smoke/cutover.sh
```

Then in a browser: sign in as a supplier and a store, open catalogue/market, create a draft,
send it, move it, open support, create a calendar event, open the messenger and send a
message. This is the S1-S7 flow; a failure stops the cutover.

## Go/no-go

The owner, the operator and the engineer each say **go** in the cutover channel. A **no-go**
for any of: missing backup rehearsal, failing smoke, unrecorded load numbers, unresolved
P0/P1, missing on-call contact, or a provider credential not tested. Record names and time.

## Production

1. Release the exact green commit to the production host (`release.sh` or the provider's
   equivalent); watch the start steps and each role's readiness.
2. Run `scripts/smoke/cutover.sh` against the production edge with a real store token.
3. Run the first real marketplace transaction end to end: supplier catalogue visible, store
   draft sent, supplier advances it, store receives it, dashboard and analytics reflect it,
   support ticket and calendar event work.
4. Record the ids of the first account, order, sale, support ticket and calendar event, the
   release commit and the time.
5. Open the dashboards and the alert channel; confirm the monitoring chat received the
   release notice.

## Rollback

A failed step returns the previous images with `release.sh rollback`; migrations are
expand-only and stay. If the previous images do not come back, the runbook is
[staging.md](staging.md). Data written during the failed window is preserved; the owner
decides whether to reconcile or restore from the pre-cutover marker.

## Post-launch

First week: the daily watch list in [operations.md](operations.md#first-week-after-launch),
the error budget and the first bottleneck. The cutover is closed only when the owner records
the first transaction, the smoke result and the week-one review.
