# G8 — Retained collaboration adaptation

**Goal:** the retained collaboration slices work under Gorbusha accounts and the reduced
product surface. The package is delivered; what still needs a real host or provider is
recorded at the end.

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
9. **G8.2 account boards.** Boards, columns, placements and board stickers carry a nullable
   `org_id`; `board_scope` admits an account board to the transaction's account and a
   personal board to its owner. Board routes resolve the panel's account from
   `X-Portal-Role` after the cabinet check, so both panels create and share account boards.
   A card has one place per board; a member may move a card another member placed. Stickers
   made on an account board belong to the account. Migration `f8a9b0c1d2e3`.
   A card made on an account board is the account's task, so every member reads, edits and
   deletes it; a personal task that landed there stays its owner's, and its placement is
   written in the account's scope. Deleting an account board deletes the account's hand-made
   tasks on it. `/v1/tasks` takes `X-Portal-Role` too, so a task's panel shows a place a
   colleague gave it. An account's task takes no attachments until account storage opens.
10. **G8.3 account rooms.** A room with `org_id` belongs to the account: `room_scope`
    admits the account's members to the room, its calls, bans, chat, recordings and board,
    while a personal room keeps its owner. Room and recording routes resolve the panel
    account; the shop's meetings screen reads the same live rooms. Migration `1a2b3c4d5e6f`.
11. **G8.7 Leo in the account's context.** A turn carries its thread's account into the tool
    scope, so task, file, meeting, room and billing reads name the account; no tool reads
    another account's rows. New read toolsets cover the account's own domains:
    `catalog.search_products`, `orders.list`, `analytics.summary` and
    `support.list_tickets`; writes keep their approval cards.
12. **G8.8 one plan catalogue on the API.** Admin › Plans and promo codes read and write
    `/v1/admin/plans` and `/v1/admin/promo-codes`, the same catalogue the pricing page sells;
    the admin screen is mounted and its mocks are gone. Admin › Finance and Settings ›
    Billing's invoice/card demo are removed because no payment provider is configured.
    Checkout and the token top-up answer `503 payments_unavailable`; the sales inquiry and
    usage read the real API.
13. **G8.9 connectors and the file manager.** Settings › Connectors is exposed on the real
    `/v1/connectors*` routes. The file manager's dormant workspace-sharing widget, the
    "shared" filter and the knowledge share picker are removed; Kanban's file picker stays.
14. **G8.11 account mail.** A supplier or store account is created with its owner, its
    membership and a Timeweb mailbox; the address comes from the slug, the generated
    password is encrypted and IMAP/SMTP are checked. The mailbox is provisioned without the
    owner entering credentials; a provider failure leaves a retryable row. See
    [17-MAIL.md](17-MAIL.md).
15. **G8.12 the inbox.** Folders and messages sync from IMAP, search and read in the cabinet,
    sandboxed HTML, attachments, seen/starred flags and SMTP send with file attachments.
16. **G8.13 whiteboards.** A shared account canvas with autosave, optimistic versions,
    WebSocket patches, cursors and presence, templates, PNG/JSON export and the branded
    canvas with no visible engine branding. See [18-WHITEBOARDS.md](18-WHITEBOARDS.md).

## Remaining, blocked on a provider or host

- Payment checkout, invoices and cards wait for the acquirer's credentials; the routes and
  the cabinet's failure path exist.
- Mail and calendar sync wait for a confirmed provider (GB-D11).
- G10's production measurements, penetration test and go/no-go wait for the production
  host, domain/TLS and LiveKit/TURN credentials.

## Verified

- Backend: tasks, meetings, billing and composition suites pass; the new account-board test
  proves a teammate sees the account's board and an outsider does not; account-room tests
  cover a teammate's list and rename; a turn test proves the thread's account reaches the
  tool scope. Python Doctor **100**, mypy strict, Ruff and import-linter 9/9.
- Frontend: **513 tests**, typecheck, build (986 files, no mocks) and React Doctor **100**;
  the admin plan catalogue, the connector section and the file manager pass their gates.
- Notes tests that invoke media tools still fail on this macOS host because `prlimit` is
  absent; the composition storage suites need the object store. Both are environment gaps,
  not access changes.
