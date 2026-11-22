# Accounts and team API

The supplier and store panels read one **account** — the supplier company or the store — and the people in it.
The backend resolves the account from the signed-in person's memberships and the `X-Portal-Role` header:

- `supplier` — `/app` sends it;
- `store` — `/store` sends it;
- without the header the backend picks the primary account, supplier first.

Types are generated from `backend/openapi.json` (`npm run api:types`); the calls live in
`src/features/settings/api/team-api.ts`.

## Endpoints

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/v1/account` | — | `AccountView` |
| GET | `/v1/account/team` | — | `TeamView` (`account`, `items`, `positions`) |
| PATCH | `/v1/account/team/{membership_id}` | `{job_title}` | 204 |
| DELETE | `/v1/account/team/{membership_id}` | — | 204 |
| POST | `/v1/account/ownership/transfer` | `{membership_id}` | 204 |
| POST | `/v1/account/team/invitations` | `{email, job_title}` | `InvitationView` (201; e-mail sent) |
| GET | `/v1/account/team/invitations` | — | `{items: InvitationView[]}` |
| DELETE | `/v1/account/team/invitations/{id}` | — | 204 |
| POST | `/v1/account/invitations/{token}/accept` | — | `AcceptedInvitationView` |

`job_title` is one of `head`, `buyer`, `analyst`, `assistant`. The title sets the rights: the head keeps
`billing` and `team`; the team screen renders the matrix from `positions`.

## Rules the server enforces

- Only a member with the `team` permission (a head) may change a title, remove a member, invite or transfer
  ownership.
- The head cannot change their own title; the owner cannot be removed or demoted.
- Ownership transfer makes the target the owner and a head; the previous owner stays a head admin.
- An invitation is one-time, bound to the e-mail and expires in 14 days. A repeated pending address answers
  `409 invitation_exists`; a foreign address sees `invitation_not_found`.
- A removed member loses access at the next request; the content they created stays with the account.
- A blocked account (`status = frozen`) loses the portal and the team API; the person's other account stays
  open (`403 account_blocked`).

## Invitation acceptance

The e-mail links to `/app/invitations/{token}`. The route is standalone and guarded by `signedInGuard`: a new
person signs in first, then the page posts the token, reloads `/v1/access/role` and opens the account's panel.
The token exists only in the e-mail; the database keeps its SHA-256.

## Development mocks

`src/features/settings/mocks/team-handlers.ts` answers `/v1/account*` while the frontend runs with mocks on.
It is registered from the settings mock registry, so production builds contain no account demo data.
