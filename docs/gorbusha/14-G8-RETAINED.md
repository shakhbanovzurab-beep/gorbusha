# G8 — Retained collaboration adaptation

**Goal:** the retained collaboration slices work under Gorbusha accounts and the reduced
product surface. This package is being delivered in parts; the table below says what is
live now and what remains.

## Delivered

1. **Account access for retained slices.** `AccountAccessPolicy` is now the production
   `ACCESS_POLICY` as well as `ACCOUNT_ACCESS`. With no explicit account it admits the rows
   of every account the person is an active member of plus their own personal rows, so the
   existing `Viewer(user_id)` call sites of files, tasks, meetings and notes keep working.
   Per-resource sharing and share levels are gone: `shared_into` returns nothing and
   `set_access` answers `sharing_not_supported`. Files, tasks and workspaces suites pass on
   the new policy.
2. **Calendar (new slice).** Tables `calendars`, `calendar_events`, `calendar_recurrences`,
   `calendar_attendees`, `calendar_external_links`; company isolation on `account_id`; the
   default calendar is created on the first event. `GET /v1/calendar/events?from=&to=`,
   `POST`, `PATCH /{id}`, `DELETE /{id}` behind the cabinet right. The cabinet's calendar
   now reads and writes these routes through TanStack Query; the demo event files are gone.
   Create, move, resize, duplicate, delete and undo create/delete work in both panels.
3. **Notes route restored.** `/app/notes` and `/app/notes/:id` are mounted; the meeting page
   uses the notes API loader and no longer imports the excluded hubs/workspace widgets. The
   share-link panel stays (notes' own API); recording links from meetings resolve again.
4. **Mail excluded (GB-D11).** No provider integration was confirmed, so the mail route and
   navigation item are removed from both panels instead of shipping a demo mailbox. The
   contract remains in the architecture for a later package.
5. **Account › Messengers removed (GB-D11).** The Telegram/Slack group is gone from the
   account settings; there are no routed team-chat screens.
6. **Jira removed from the kanban UI (GB-D7).** The sync dialog, the empty-state button and
   the switcher item are gone; the board screens already call `/v1/boards`.
7. **Kanban mocks deleted.** The kanban slice's mock handlers are removed from the mock
   registry and its `mocks/` directory is deleted; the screens use the real board API.
8. **Canonical pages for Leo.** The agent's page list drops `/app/mail` and gains
   `/app/notes` and `/app/notes/:id`, keeping the gate green.

## Remaining G8 work

- **G8.2 account boards.** Boards are still personal; account boards shared by members need
  a board `account_id`, a board resource and placement changes. Personal boards, permissions
  and account isolation already work.
- **G8.3 account rooms.** Rooms carry `org_id` and now read through the account policy, but
  the cabinet still opens personal rooms; an account room flow (and `/store/meet` parity)
  is not wired.
- **G8.7 Leo account context.** Leo still uses the retained workspace thread scope; the
  account toolset rewrite (catalog/orders/analytics/support tools, no workspace/hub tools)
  is not done.
- **G8.8 Studio/billing.** Upgrade and `/v1/settings/usage` already read the API; admin
  billing and the unified Gorbusha plan catalogue/entitlement gates remain.
- **G8.9 Connectors.** The OAuth core remains, but the settings screen is not exposed; mail
  and calendar sync stay out until a provider is confirmed.

## Verified

- Backend: files, tasks and workspaces suites pass under the account policy; calendar tests
  cover existence/isolation, create/list/update/cancel and an invalid window; the local API
  created and listed a real event.
- Frontend: **554 tests**, typecheck, build, React Doctor **100**; notes routes, mail removal
  and the Leo page gate pass.
- Backend gates: Python Doctor **100**, mypy strict, Ruff, import-linter 9/9.
- Notes tests that invoke media tools still fail on this macOS host because `prlimit` is
  absent; that is the documented environment gap, not the access change.
