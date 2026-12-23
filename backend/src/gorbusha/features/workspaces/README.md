# workspaces

The accounts of the platform, suppliers and stores: their status, profile, members, roles and invitations, and the share records that bring a member's file into an account. It owns the **one access policy** every slice with shareable resources calls, the row-level security behind it and the account's audit log.

- Plan: [docs/plan/slices/workspaces.md](../../../../../docs/plan/slices/workspaces.md).
- Decisions: [ADR 0039](../../../../../docs/adr/0039-one-account-per-person-with-workspaces.md) (one account, workspaces of the person's home, one Leo), [ADR 0053](../../../../../docs/adr/0053-workspaces-access-rls-invitations-and-deletion.md) (RLS across a person's workspaces, invitations, member and workspace deletion, seats before billing), [ADR 0123](../../../../../docs/adr/0123-stores-pay-in-cash-and-access-follows-the-account.md) (cash payment, access by the account alone).

## Public surface

Other slices import only `contracts` (the package) and `contracts.events`:

| Item | What it is |
|---|---|
| `AccessPolicy` (`ACCESS_POLICY`, `ACCOUNT_ACCESS`) | The predicate a slice puts into its own query (`readable`, `manageable`) and the batch re-check of search hits (`filter_readable`). `application/account_policy.py` is the only implementation: an account's row opens to every active member of an active account, a personal row to its owner; `shared_into` is always empty and `set_access` refuses |
| `Viewer` | The person reading; `within` narrows a list to one account, never Leo |
| `ShareableResource` (core) | Declared on a slice's `FeatureModule.shareable` for each table it shares, naming its id, owner, workspace and access columns |
| `MembershipReader` (`MEMBERSHIP_READER`) | A person's active memberships, read in the caller's transaction; the account transfer guard |
| `AuditLog` (`AUDIT_LOG`) | One audit row in the caller's transaction |
| `SeatAllowance` (`SEAT_ALLOWANCE`) | Billing's seats; until billing binds it, every join is refused |
| `KnowledgeTransfer` (`KNOWLEDGE_TRANSFER`) | files' transfer route: the member's shared item becomes the workspace's upload, the file's items elsewhere are withdrawn, one `file_transferred` audit row (step 9a) |
| `contracts.events` | `workspaces.workspace.*`, `.member.*`, `.team.deleted`, `.project.deleted`, `.access.changed`, `.meeting.*`, `.knowledge_item.*` |

Slices that must act when an account tool is switched bind `ACCOUNT_TOOLS` (`contracts/tools.py`); they run in
the transaction that saves the switch.

## Rules the domain holds

- `domain/roles.py` — the permission matrix of the cabinet's `roles.ts`: owner-only billing, deletion and export; admins manage people, settings, sources and usage; members invite when the workspace allows it; only admins invite admins; nobody manages the owner or themselves.
- `domain/memberships.py` — `active`, `hidden` (the account's deletion window), `removed`; a workspace always keeps a standing owner; the successor of an erased only owner is the longest-standing admin, else member.
- `domain/access.py` — the names of the levels and grantees the stored rows still carry; reading does not follow them.
- `domain/seats.py`, `slugs.py`, `invitations.py`, `audit.py` — seats held by members and pending invitations; immutable slugs in every script; one-time invitation tokens stored as SHA-256; the closed set of audit actions.
- `application/admin_accounts.py` — the operator's changes of an account's status: a waiting account opens when its cash payment is confirmed (`POST /v1/admin/accounts/{id}/payment-received`), an active one is blocked and returned; each writes one audit row with its reason.

## Monitors and guide

- inv-14: the hourly self-test pages on `PolicyDisagreesWithRls` when the policy would open a workspace row outside a person's workspaces; inv-16: the daily check pages on `WorkspaceOverSeats` ([runbook](../../../../../docs/runbooks/alerts.md#policy-disagrees-with-rls)).
- Slices with shareable resources follow [docs/access.md](../../../../../docs/access.md).
- `files.file.deleted` (consumer `workspaces.withdraw_deleted_file`, subscribed by files through workspaces' port, so that workspaces does not depend on files) takes a deleted personal file out of every workspace it was shared in, with its grants and one `knowledge_item.removed` each.
