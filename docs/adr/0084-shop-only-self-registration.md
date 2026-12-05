# 0084 — Only a shop registers itself

- **Status:** accepted by the owner on 2026-12-05.
- **Context:** public registration and the first-account onboarding both offered two
  roles: supplier and store. The owner wants supplier accounts opened by the operator only,
  because a supplier is onboarded with its price lists and catalogue, not by a form.

## Decision

1. `/app/register` and the onboarding screen create a store account only. The “who are
   you?” step is removed; the company, contacts, email code and payment steps stay.
2. `POST /v1/auth/register` accepts `account_kind=store`; any other value is a validation
   error. `POST /v1/accounts` (the signed-in onboarding) also accepts `store` only.
3. A supplier account is provisioned by the operator. The operator creation flow is the
   account-moderation package (GB-D9); this ADR fixes the boundary, not the operator UI.
4. Existing supplier accounts keep working; their members are not affected.

## Consequences

- The registration wizard loses one step and the role cards.
- The backend still supports creating a supplier through the internal lifecycle service,
  which the operator flow will call; the public routes do not expose it.
