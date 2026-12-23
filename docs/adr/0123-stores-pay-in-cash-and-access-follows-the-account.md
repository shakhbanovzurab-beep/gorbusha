# ADR 0123 — Stores pay in cash, and access follows the account alone

- **Status:** accepted by the owner on 2026-12-23.
- **Amends:** [ADR 0095](0095-accounts-opened-by-the-admin.md) (a waiting store paid in the cabinet),
  [ADR 0054](0054-billing-plans-payments-trials-and-refunds.md) (acquirers and the subscription ledger),
  [ADR 0053](0053-workspaces-access-rls-invitations-and-deletion.md) and
  [ADR 0059](0059-tasks-one-store-boards-action-items-and-jira.md) (levels, grants, teams, a parent and a
  named reader).
- **Follows:** [ADR 0119](0119-dependency-direction-is-enforced-everywhere.md), whose reachability test named the
  code no process runs.

## Context

The admin could open a store as «Ожидает оплаты», but nothing could open it afterwards: the payment page in
the cabinet was never built, and the server code behind it (a T-Bank client, its root certificate, routes,
retries) was reached by no process. The owner takes the payment personally, in cash.

The same test named more code of the earlier product: teams, access levels with grants, the access policy that
read them, company domains, action items of a meeting and the Jira mapping. Production has been reading through
the account policy since G0.3, while the tests still checked the earlier one.

## Decision

1. **A store pays the platform's owner in cash.** The admin opens it with «Ожидает оплаты»: the account is
   `pending` and does not work. After taking the money the admin presses «Оплата получена»
   (`POST /v1/admin/accounts/{id}/payment-received`): the account becomes `active` in one transaction with one
   audit row (`resumed`, reason `payment_received`). A repeat changes nothing; an account in another state is
   409 `account_state_conflict`.
2. **The store is told why it is closed.** A person whose accounts are all waiting gets 403
   `account_awaiting_payment` instead of `account_blocked`, and the cabinet explains it after sign-in.
3. **No acquirer is connected.** The T-Bank client, its certificate, the settings `BILLING_*`, the registration
   payment and the subscription ledger are deleted. An account's members get the account's plan, so opening an
   account needs no subscription record. The table `payment_transactions` stays, with its export and erasure,
   and so does the inv-4 counter; both are the place an acquirer would return to.
4. **Access follows the account.** A row of an account opens to every active member while the account is
   active; a personal row opens to its owner. `AccountAccessPolicy` is the only policy, and the isolation tests
   check it. Levels, grants, teams, the parent and named-reader rules, and the reference model for them are
   deleted. `Viewer.within` narrows a list to one account.
5. **The code nothing runs is deleted** with its tests: also the action items, member matching and Jira mapping
   of `tasks`, and the company domains and join requests of `workspaces`.
6. **The invitations by email stay** in `UNWIRED`: inviting employees is a wanted feature with its own task.

## Consequences

- Columns and tables of the removed rules (`access`, `resource_grants`, `teams`) stay in the database. The rows
  open nothing, and dropping them is a separate migration.
- A payment leaves an audit row, not a money record: the amount and the date of the cash are kept by the owner.
- Connecting an acquirer later starts from ADR 0054, not from the deleted code.

## Alternatives rejected

- **Reuse unblock for a waiting store.** It would write a wrong reason to the audit log and let a blocked account
  and an unpaid one look the same.
- **Keep the deleted code for later.** It was already diverging from what production does, and tests of the old
  policy gave false confidence. Git keeps it.
