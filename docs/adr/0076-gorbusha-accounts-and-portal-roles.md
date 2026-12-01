# ADR 0076 — Gorbusha accounts, memberships and portal roles

- **Status:** proposed; needs the owner's confirmation (GB-D2, GB-D9 in [06-DECISIONS.md](../gorbusha/06-DECISIONS.md)).
- **Packages:** `accounts`, `identity`, `files`, `tasks`, `meetings`, `notes`, `calendar`, `mail`, `support`, `billing`, `agent`, `admin`.
- **Context documents:** [Gorbusha functional map](../gorbusha/01-FUNCTIONAL_MAP.md); [Gorbusha reconciliation](../gorbusha/02-SHOSAI_RECONCILIATION.md); [target architecture](../gorbusha/03-ARCHITECTURE.md) §3, §6–§7; [ADR 0039](0039-one-account-per-person-with-workspaces.md), [ADR 0053](0053-workspaces-access-rls-invitations-and-deletion.md) (superseded for Gorbusha).

## Context

Gorbusha's tenancy is a person with Personal and several workspaces, roles `owner|admin|member|guest`, per-resource
access levels and `resource_grants`. The Gorbusha frontend has none of that surface:

- a person enters a **portal** (`/app` for a supplier, `/store` for a store, `/admin` for an operator);
- a company is a **supplier account** or a **store account**;
- a team has job titles `head|buyer|analyst|assistant` that carry five permissions
  (`cabinet|prices|orders|billing|team`);
- there is no screen for sharing an individual record, no projects, no teams, no workspace switcher.

The Gorbusha pages and the demo accounts also show a person with both `supplier` and `store` roles, and the
operator as a separate role.

## Decision

1. **A person has one identity and one home.** Identity keeps auth, sessions, profile, consents, export and
   deletion.
2. **A company is an account** with a kind (`supplier|store`), a home, a status, a plan and a company profile.
   Supplier and store profiles are separate tables over the same account.
3. **A person joins an account through a membership** with a job title and an owner flag. Job titles derive the
   five permissions. The last head cannot leave; ownership transfer is explicit.
4. **All account resources are organization-level.** There are no per-resource grants, access levels, projects
   or teams. A read is allowed when the membership is active and the permission covers the resource; a write
   additionally checks the permission. RLS (`account_id = app_account_id()`) is the second line.
5. **The portal role is derived**, not stored as a grant: `supplier`/`store` from active memberships, `admin`
   from the operator flag. `/v1/access/role` returns `{role, roles, home}`.
6. **The active account** is the primary membership of the portal role; a person with several accounts of one
   kind may send `X-Account-ID`, which the server verifies. A path that names an account is a check, not a
   grant.
7. **Onboarding is operator-first**: the operator creates the account and invites the head; self-service
   registration and plan purchase are a later phase. Invitations are one-time e-mails bound to the address.
8. **Blocking is account-level**: a blocked account's members lose access, the person's other account is
   unaffected. Block/unblock/approve/pause are audited.
9. **A person joins only accounts of their home** at launch. Cross-home membership is a future decision.

## Consequences

- `organizations` becomes `accounts`; `org_id` becomes `account_id`; `projects`, `teams`, `team_members`,
  `resource_grants` and workspace shares are dropped.
- Every retained Gorbusha slice changes its scope: files, tasks, meetings, notes, calendar, mail, support,
  billing and agent read/write in the active account.
- The access-policy shape stays so slices keep their predicates; the implementation is account-based and
  cheaper than the grant model.
- The admin users screen becomes account-aware; a multi-role person appears in the account directory.
- The frontend team section moves to the API; permission-aware navigation follows.

## Alternatives Considered

- **Keep workspaces with `access=organization`.** Lower migration risk, but dead tables, joins and concepts
  with no screen; violates the no-capability-without-consumer rule.
- **Person-only tenancy.** Cannot represent a supplier/store team.
- **Per-resource sharing.** Not in the frontend; would add UI and backend complexity.
- **Public self-service registration now.** Needs a registration UI, captcha, e-mail verification, plan
  selection and moderation; not in the current frontend.

## Revisit When

- A person needs to belong to accounts of another home → legal review, directory and profile copy.
- The product adds a workspace-like collaboration space or per-record sharing → a new tenancy level, not a
  silent reuse of Gorbusha's.
- Self-service onboarding is approved → add registration, verification, plan selection and moderation to the
  same account model.
