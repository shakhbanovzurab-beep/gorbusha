# Gorbusha backend — implementation plan

- **Status:** plan. Implementation starts only after the owner confirms the open decisions in
  [06-DECISIONS.md](06-DECISIONS.md) that block the first package.
- **Rule:** every package is production code. No temporary solutions, no TODOs instead of implementation, no
  demo shortcuts. A package is done when its behaviour, tests, migrations, contracts, docs and gates are done.
- **Source of truth for the product:** [01-FUNCTIONAL_MAP.md](01-FUNCTIONAL_MAP.md). **Architecture:**
  [03-ARCHITECTURE.md](03-ARCHITECTURE.md). **Contracts:** [04-API_CONTRACTS.md](04-API_CONTRACTS.md).

## 1. How the work runs

1. One agent per package, one package per session; the package prompt names its slices, steps and gates.
2. The first session writes the package plan (if the package spans several sessions); later sessions implement
   the next step from that plan.
3. Every step is a vertical increment: domain → application → infrastructure → HTTP/WS/task channel → tests →
   OpenAPI/client types → docs. A step that only adds tables or only adds routes is not a step.
4. The frontend moves off its mocks in the same step that ships the API. The mock registry entry and
   `frontend/docs/<slice>-api.md` are updated; a slice leaves `unserved-slices.ts` when its API lands.
5. The quality gates run once after the task is complete, not after every edit. A task with a failing gate is
   not finished.
6. Commit only after the user says «Принято»; one logically complete task is one commit; push immediately.
7. No branch, no worktree, no `git add .` (the repository may have another session's work).

## 2. Mandatory skills and quality gates

### 2.1 Skills by zone

| Zone | Skills to load before working | When |
|---|---|---|
| Backend (`backend/`) | `fastapi` | every backend design or edit |
| Python code health | `python-doctor` | before running `python-doctor`/`mypy` |
| Frontend (`frontend/`) | `vercel-react-best-practices`, `vercel-composition-patterns`, `vercel-react-view-transitions`, `web-design-guidelines` | every frontend design or edit |
| React code health | `react-doctor` | before running `react-doctor` |
| Docker/Compose | `docker-project-foundations`, `docker-build-strategies`, `docker-compose-patterns`, `docker-destructive-guardrails` | when Docker files or commands change |
| Leo / agents | `agent-architecture` + `docs/design/leo/ARCHITECTURE.md` | when designing Leo tools, approvals, memory |
| Architecture, data model, interfaces | `docs/design/ARCHITECTURE.md` (document) | every design that touches tenancy, data, interfaces, async |
| UI components | the `shadcn` skill from `frontend/AGENTS.md` (install with `npx skills add shadcn/ui` if absent) | when editing `src/components/ui` or shadcn composition |

**Not mandatory, useful for design sessions:** `api-design` (request/response shape, pagination, versioning),
`data-storage` (schema/indexing), `messaging-streaming` (queues), `observability` (metrics/SLOs),
`system-design-method`/`architecture-diagram` (design documents). They do not replace the mandatory skills.

### 2.2 Commands

| Gate | Command, from the directory | Pass condition |
|---|---|---|
| Backend doctor | `cd backend && uv run python-doctor . --score` | prints `100` |
| Backend typing | `cd backend && uv run mypy .` | no errors, strict |
| Backend lint/format | `cd backend && uv run ruff format --check . && uv run ruff check .` | clean |
| Architecture | `cd backend && uv run lint-imports` | all contracts kept |
| Backend tests | `cd backend && uv run pytest` | all pass; coverage does not fall |
| Backend security | `cd backend && uv run bandit -r src && uv run pip-audit` | clean/accepted |
| Frontend doctor | `cd frontend && npm run doctor -- --score` | prints `100` |
| Frontend type/test/build | `cd frontend && npm run typecheck && npm test && npm run build` | clean |

CI repeats the gates and adds Semgrep, the file-length check, the route snapshot, the model-facing English
test and the schema test. A red CI on `main` is fixed before any other work.

### 2.3 Definition of done for every package

- The package's behaviour is implemented end to end; no mock remains on the frontend for the shipped slice.
- Domain rules have unit tests; integration paths have PostgreSQL/worker/WS tests; contract tests cover
  OpenAPI, generated types and error codes; tenant isolation tests cover every account-scoped table.
- Migrations: expand-only, working downgrade, schema test clean, test database returned to its initial state.
- OpenAPI updated; `frontend/src/lib/api/generated/schema.d.ts` regenerated; `tooling/api-types.test.ts` passes.
- Slice `README.md` updated; a significant architectural decision has an ADR.
- All applicable gates pass at 100; staging smoke passes; the test database is clean.
- Self-review: philosophy (does it lower the operator's load?), architecture, performance, security,
  readability, typing, error handling, duplication, feature-first structure, compliance with `.claude/CLAUDE.md`.

## 3. Target layout

```
backend/src/gorbusha/
  core/…                          # reused from Gorbusha
  features/
    identity/ accounts/ catalog/ orders/ sales/ messaging/ api_access/ analytics/
    files/ tasks/ meetings/ notes/ calendar/ mail/ support/ billing/ agent/ studio/ alerting/
  composition/ entrypoints/ migrations/
backend/tests/
  core/ features/<slice>/ composition/ architecture/ model_facing/ harness/ support/
frontend/src/features/<slice>/    # existing features; mocks removed as APIs land
```

Each slice:

```
features/<slice>/
  contracts/        # public ports, DTOs, errors, events (the only cross-slice import)
  domain/           # pure rules, no framework/driver
  application/      # use cases, transactions, permissions
  infrastructure/   # tables, repositories, adapters
  channels/         # http/, ws/, tasks, subscriptions, agent tools
  module.py         # FeatureModule: build, models, events, handlers, routers, tools
  README.md
```

File limits: backend hand-written source ≤ 300 lines; frontend ≤ 200. Split by responsibility before the limit.

## 4. Phases and dependency graph

```
G0 foundation/accounts
 ├─ G1 catalog ── G2 orders ── G3 sales ── G5 api access
 │                     └────── G6 analytics
 ├─ G4 messaging
 ├─ G7 support
 ├─ G8 retained collaboration (files, tasks, meetings, notes, calendar, mail, Leo, studio, billing)
 └─ G9 frontend adaptation (runs with each package; consolidated release gate)
                     G10 production hardening after G0–G8
```

G0 is the only hard blocker. G1 and G4 can run in parallel after G0. G2 waits for G1. G3 waits for G2. G5 waits
for G1–G3. G6 waits for G2–G3. G7 can run after G0. G8 can run after G0 in parallel with G1–G7. G9 accompanies
each package and is verified as a whole before G10. G10 is last.

## 5. Packages

### G0 — Foundation, rebrand and accounts

**Goal:** one production foundation with Gorbusha identity, account tenancy, portal roles and the adapted
identity; the existing retained slices keep working under the new tenancy.

**Depends on:** nothing. **Blocks:** everything.

**Slices:** `identity` (adapt), `accounts` (new, absorbs `workspaces`), `core` (reuse), `composition`
(rewire), `entrypoints` (rename/roles).

**Steps:**

1. **Rebrand and package identity.** Two parts, so the code and the infrastructure are not renamed blind.
   - **Code and product:** rename the Python package `shosai` → `gorbusha`, project name, console script,
     Docker image and user, user-facing text, model-facing text, docs titles, OpenAPI title, generated clients.
     Keep HTTP paths and cookie semantics.
   - **Operational identifiers:** the `shosai_*` metric namespace, `shosai:` Valkey namespace, `shosai_admin`/
     `shosai_connect` cookies, database roles/names, bucket names and registry image tags stay in G0; renaming
     them is a cutover migration with its own runbook (GB-D1). Configuration variable names have no product
     prefix and are unchanged. This avoids invalidating live metrics, keys, grants and buckets in one mechanical
     change.
   Acceptance: `uv run pytest` passes (except environment-only tests documented in the report); no import of
   `shosai` remains; the image starts all four roles; the gates are 100.
2. **Account model.** Two parts so the retained slices keep working while the model changes.
   - **G0.2a (done): add the model.** `organizations` gains `kind`, `status`, common company fields and a plan
     link; `supplier_profiles` and `store_profiles` hold the kind profiles; memberships gain `job_title` and
     the generated `is_owner`; invitations name a job title; `AccountReader` and `GET /v1/access/role` expose
     them. The table and column names (`organizations`, `org_id`) and the workspace-era tables stay as a
     documented bridge.
   - **G0.2b: rename and remove.** `organizations` → `accounts`, `org_id` → `account_id`, drop `projects`,
     `teams`, `team_members`, `resource_grants`, workspace shares and workspace-only columns, and move RLS to
     `app_account_id()`. This is the mechanical migration that follows the functional model.
3. **Account access policy (done in G0.3).** `AccountAccessPolicy` under `ACCOUNT_ACCESS`:
   `readable(resource, viewer)` = the row's account equals `viewer.account_id`, plus the viewer's own personal
   rows; `manageable` uses the same boundary; `set_access` refuses per-resource sharing. `Viewer` carries the
   account and permissions and `require(permission)` is the route dependency. Keep the `ShareableResource`
   declaration shape so slices do not change their read predicates. The retained Gorbusha slices keep
   `ACCESS_POLICY` until G8 removes workspace sharing; both policies co-exist as the documented bridge. The
   RLS wrappers `app_account_id()`/`app_member_account_ids()` name the transaction account for G0.2b. Isolation
   tests: a member of two accounts reads only the current one; a foreign account cannot change a row.
4. **Identity adaptation (done in G0.4).** `/v1/access/role`; `Me` unchanged plus optional `accounts`; admin
   user fields `account_kind`, `account_status`, `company`, `company_id`, `city`, `account_detail`;
   account-level block/unblock through `/v1/admin/accounts/{id}/block|unblock`, audited and enforced by the
   portal and the team API; session and refresh unchanged. Acceptance: a multi-role demo person enters `/app`
   and `/store`; a foreign role is redirected; the admin sees kinds. The admin account directory, onboarding
   and approve/pause actions remain for the account-moderation package (GB-D9).
5. **Accounts API and team.** `/v1/account`, `/v1/account/team`, invitations, accept, ownership transfer;
   permission matrix enforced; invitation e-mail through core e-mail. Acceptance: invite → accept → limited
   buyer; remove → next request denied; last head cannot leave. **Done in G0.5:** the account read, team read,
   job-title change, member removal, ownership transfer and invitations with their 16-language e-mail template,
   accept and revoke. The frontend accept page `/app/invitations/{token}` follows in G0.9.
6. **Composition and roles (done in G0.6).** The account policy and reader are ports (`ACCOUNT_ACCESS`,
   `ACCOUNT_READER`); identity declares the account reader it now reads. Metadata, the route snapshot and the
   import-linter contracts are updated; the four process roles start over the full slice list. Account-scoped
   export/deletion is not part of G0: the marketplace slices own no data yet, and the retained collaboration
   slices keep the person registry until their own account-data handlers land with account moderation.
7. **Frontend switch (done in G0.7).** Settings › Team reads `/v1/account/team` and the invitations API,
   changes titles, removes members, transfers ownership and revokes invitations; the screenshot-era local
   list is gone. The invitation link opens `/app/invitations/{token}`, accepts and returns to the account's
   panel. `X-Portal-Role` follows the panel, and the admin user card blocks and unblocks the account through
   `/v1/admin/accounts/{id}`. Demo accounts stay in the development mocks only; the production build contains
   no mock data. The API contract is described in `frontend/docs/accounts-api.md`.

**Acceptance:** a person signs in, gets a role, sees their account and team; a foreign account is invisible;
the admin sees supplier/store kinds; all retained slices start; gates 100; staging smoke.

**Tests:** account domain (job titles, permissions, ownership), RLS isolation, invitation expiry/replay,
portal role resolution, migration up/down, route snapshot, model-facing English.

### G1 — Catalog and pricing

**Goal:** the supplier imports price lists, the catalogue and markup produce sale listings, and the store
market reads them.

**Depends on:** G0. **Blocks:** G2, G5, G6.

**Slices:** `catalog` (new), `files` (upload purpose), `billing` (limits, read-only port), `analytics`
(events).

**Steps:**

1. **Domain and tables.** Vendors, price lists, imports, products, offers, markup rules/overrides, listings,
   views, automation. Product key normalization, category classifier, offer place, stock aggregation, markup
   precedence, sale price, listing recompute. Migration with partitions for price history. Acceptance: domain
   tests pass; schema test clean; tenant isolation.
2. **Upload and import pipeline.** `POST /v1/me/uploads` purpose `price_list`; `POST /v1/catalog/price-lists`;
   task `catalog.parse_price_list` on the `bulk` queue; parser strategies for `price|preorder|stock`;
   `python-calamine` for xlsx/xls, stdlib CSV; row validation, error report, atomic replace; status
   `processing|ready|failed`. Acceptance: a 50k-row workbook imports p95 ≤ 60 s on the test host; a corrupt
   file fails with a code; a re-upload replaces offers without duplicates.
3. **Supplier catalogue reads.** `/v1/catalog/products` with filters/sorts/cursors; product detail with offers
   and history; totals and facets. Acceptance: p95 300 ms on a seeded 5M-offer account; no N+1; isolation.
4. **Markup API.** Rules CRUD/toggle, overrides single/bulk/clear, resolution and recompute. Acceptance:
   precedence tests; a rule change updates listings within one task; no negative price.
5. **Market projection and reads.** `market_listings` materialized on import/markup change; `/v1/catalog/market`
   with sale price, stock, supplier profile; facets; keyset pagination. Acceptance: a store sees sale prices,
   never purchase/markup; a supplier filter shows that supplier's price; p95 500 ms at 2.5M listings with
   representative filters; isolation.
6. **Views, SQL, exports.** Saved views; restricted SQL over an account-scoped read-only view; export job/stream
   for xlsx/csv/md/pdf; limits and timeouts. Acceptance: SQL grammar tests and fuzz; no cross-account read;
   1 000-row cap; export file opens.
7. **Automation.** Settings, manual run, run history, recalculation and price-change events; auto-update is
   **not** implemented without a source (GB-D10); a scheduled re-parse of the latest immutable file may be
   enabled only if the owner defines it. Acceptance: manual run is idempotent; history is visible; a recalc
   updates listings; no hidden fetch.
8. **Frontend switch.** `features/prices` and `features/products` move off the Zustand demo to the generated
   client; mocks deleted; store market uses the API's sale price; the editable draft price remains a frontend
   issue for G2. Acceptance: all catalogue screens work on `dev:api`; no mock; typecheck/tests/build/doctor 100.

**Acceptance:** supplier imports and sees products; markup produces sale prices; store market searches and
compares; purchase prices never leak; gates 100.

**Tests:** parser fixtures for three file shapes, malformed files, duplicate rows, property-based price
computation, category table, markup precedence, listing recompute, market query plans, SQL parser, export,
tenant isolation.

### G2 — Orders and drafts

**Goal:** a store collects a multi-supplier draft and sends it; a supplier processes the resulting order to
delivery; both see one truth.

**Depends on:** G1. **Blocks:** G3, G5, G6.

**Slices:** `orders` (new), `catalog` (listing price/stock), `messaging` (write link, optional), `analytics`.

**Steps:**

1. **Domain and tables.** Draft, draft item, order, item, event, reservation, sequence. Canonical statuses,
   transition graph, role rules, price authority, quantity bounds, reservation rules. Migration. Acceptance:
   property-based state machine (no illegal transition, no negative stock, no double reservation).
2. **Draft API.** Create/read/update/delete draft; add/update/remove items; grouping by supplier; totals; merge
   the same product+supplier; snapshot name/SKU/price. Acceptance: the draft matches the UI shapes; a foreign
   store cannot read; a supplier cannot create a draft.
3. **Send and split.** Atomic send: lock draft, revalidate listings, reserve stock, create one order per
   supplier, copy items, write events, mark draft split; `409 price_changed`/`stock_unavailable`. Acceptance:
   mixed draft → N orders; a retry sends once; one supplier's failure rolls back all; reservations exist.
4. **Supplier and store projections.** `/v1/orders` lists by role; order detail with timeline; status
   transitions; cancel rules; expected date; payment/delivery fields. Acceptance: both sides see the same
   number/status; labels map; illegal transition 409; cancel releases reservations.
5. **Order events and audit.** Every transition writes an event with actor; admin/account audit; outbox event
   `orders.order.*`. Acceptance: timeline matches events; audit is append-only; no PII in events.
6. **Stock consumption/release.** Delivery consumes reservations and decrements listing stock; cancellation
   releases; an import overwrites stock but does not lose reservations; a scheduled job expires stale
   reservations. Acceptance: no oversell under concurrent orders; expiry works.
7. **Frontend switch.** `features/commerce` and `features/store-orders` move to one API; status enums map to
   canonical; the draft price editor is removed or converted to a negotiation request (GB-D4); mocks deleted.
   Acceptance: store draft/send; supplier queue/status; no mock; gates 100.

**Acceptance:** end-to-end S2/S3 from [01-FUNCTIONAL_MAP.md](01-FUNCTIONAL_MAP.md) §8; one order truth;
reservations hold; gates 100.

**Tests:** state machine, split atomicity, idempotent send, concurrent orders on one listing, price change,
stock exhaustion, cancellation, role permissions, tenant isolation, query plans.

### G3 — Sales

**Goal:** the store sees its consumer sales by channel; the data arrives from external channels.

**Depends on:** G2 (for the store account and open platform primitives; the read model can start earlier).
**Blocks:** G5 (sales scopes), G6 (store dashboard).

**Slices:** `sales` (new), `api_access` (scopes/routes; coordinated with G5), `analytics`.

**Steps:**

1. **Domain and tables.** Sale, item, channel, status, totals, margin, external id uniqueness, manager, bot
   username. Migration and partitions if volume requires. Acceptance: totals/margin tests; isolation.
2. **Read API.** `/v1/sales` with period/channel/search/cursor and totals. Acceptance: only paid sales count
   in revenue/margin; pending/refunded counts separate; p95 300 ms.
3. **Ingestion.** `POST /v1/open/sales` with `Idempotency-Key` and `external_id`; validation; upsert; event.
   The scope is added to `api_access` (GB-D5). Acceptance: repeat returns the same sale; a different payload
   with the same key is 422; the store's channel/totals update.
4. **Telegram bot command.** A sale command on the account bot creates the same sale; the bot username is
   stored. Acceptance: bot command → sale visible; duplicate command idempotent.
5. **Frontend switch.** `features/store-sales` moves to the API; the bot banner links to Settings › API.
   Acceptance: no mock; filters/totals/sheet work; gates 100.

**Acceptance:** S4 works; sales are truthful; gates 100.

### G4 — Messaging

**Goal:** suppliers and stores talk in real time; support chats are possible.

**Depends on:** G0. **Blocks:** G7 (support chat) can start after the message model.

**Slices:** `messaging` (new), `files` (attachments), `accounts`, `support` (link), `core/kv` (presence).

**Steps:**

1. **Domain and tables.** Conversation, message, attachment, reaction, pin, block, read state, sequence.
   Conversation kinds, membership, block rules, edit window, soft delete. Migration. Acceptance: domain tests;
   isolation.
2. **REST.** List/open conversations, history after/before seq, send with `client_id`, edit/delete/react/pin,
   read, block, pin/hide. Acceptance: gapless seq; retried send one message; foreign conversation 404; blocked
   send 403.
3. **Attachments.** Upload purpose `message_attachment`; image/video/document/audio/video-note/location
   bodies; signed download; size/type limits. Acceptance: previews render; no orphan files; cleanup.
4. **WebSocket.** Ticket, hello, subscribe, send, read, presence, ping/pong; reconnect history. Acceptance:
   delivery p95 ≤ 1 s to an online peer; ordering by seq; a reconnect gets the gap; 1 000 sockets in a load
   test (or the measured limit); no cross-account topic.
5. **Presence and read receipts.** Valkey TTL, online flags, last-read per user, one/two checks. Acceptance:
   disconnect clears presence; read receipt updates the sender.
6. **Frontend switch.** `features/messenger` and `features/store-messenger` collapse to one API-backed model
   with a WS client; optimistic updates; mocks deleted; the composer keeps its attachment/voice features.
   Acceptance: two browsers chat; read receipts/presence/reactions/pins; gates 100.

**Acceptance:** S5 works; no demo store; gates 100.

### G5 — API access and the open platform

**Goal:** external systems integrate with scoped keys, open endpoints, signed webhooks and a Telegram bot.

**Depends on:** G1–G3. **Blocks:** nothing after it, but G6/G8 consume its event/log conventions.

**Slices:** `api_access` (new), `catalog`, `orders`, `sales`, `messaging` (notifications optional),
`core/kv`, `core/crypto`, `core/tasks`.

**Steps:**

1. **Keys and scopes.** Tables, prefix/hash, create/list/update/revoke/delete, environment, expiry, rate limit,
   scopes by account kind; secret shown once; permission `team`. Acceptance: no plaintext secret stored; a
   revoked key fails at once; forbidden scopes 422; isolation.
2. **Open API read routes.** Products, stock, prices, orders, suppliers, stores; account-scoped projections;
   cursor pagination; minimal shapes. Acceptance: contract tests; p95; no internal fields.
3. **Open API write routes.** Price/stock update, order create/patch, sales create; `Idempotency-Key`;
   outbox events. Acceptance: idempotent; state machine; webhook event emitted.
4. **Rate limits and request log.** GCRA per key; 429 + `Retry-After`; log rows (async/batched) with key,
   method, path, status, duration, error, request id, IP; retention/partition; log survives key deletion.
   Acceptance: over-limit 429; log query filters/totals; no secret/body logged.
5. **Webhooks.** Endpoint CRUD, secret shown once, test delivery, delivery history; HMAC signing; SSRF guard;
   retries/backoff; endpoint failure count. Acceptance: signature verifies; retry attempts visible; a private
   URL is rejected; no redirects.
6. **Telegram.** Connect/validate token/chat, events, mode, pause/disconnect; encrypted token; webhook secret;
   bot commands for price/stock/orders/sales; polling fallback. Acceptance: a test bot connects; a command
   updates data; disconnect stops updates.
7. **Playground and docs.** Execute a safe GET as a key; return status/duration/request id/body; write the log;
   the docs are generated from the open API. Acceptance: playground matches an external call.
8. **Frontend switch.** `features/api-access` moves from the mock API to `/v1/api-access/*`; account path
   resolved by the server; keys/webhooks/Telegram/logs/playground work. Acceptance: no mock; gates 100.

**Acceptance:** S6 works; the open API is stable, documented and safe; gates 100.

**Tests:** key hashing/compare, scope matrix, rate limit, idempotency, tenant isolation, SSRF, signature
vectors, retry/backoff, log retention, bot validation, contract snapshot.

### G6 — Analytics and the admin ecosystem

**Goal:** the three dashboards show truthful, fast numbers.

**Depends on:** G1–G3. **Blocks:** nothing.

**Slices:** `analytics` (new), `orders`, `catalog`, `sales`, `accounts`, `admin-dashboard` (frontend).

**Steps:**

1. **Account metrics projection.** Daily account rows from order/catalog/sales events; idempotent by event;
   business zone; rebuild command. Acceptance: totals match source; replay writes once; p95 dashboard read.
2. **Supplier dashboard API.** Revenue points/total/previous/delta, order counts, average, top stores/categories/
   products, catalogue health, margin. The employee/department/direction dimensions are returned only if the
   owner defines their source (GB-D10); otherwise the frontend adapts (G9). Acceptance: numbers reconcile.
3. **Store dashboard API.** Spend points/total, active/shipped/draft, suppliers, average, out-of-stock, top
   suppliers, categories, recent, attention. Acceptance: matches orders/catalog.
4. **Ecosystem API.** Stores/suppliers, one order funnel (both current cards are the same orders), catalogue,
   top stores/suppliers, attention, recent flows. Acceptance: no double counting; operator-only.
5. **Rebuild and reconciliation.** Nightly rebuild of the last N days; count/amount comparison; alert on drift;
   `analytics_projection_state`. Acceptance: a deleted event/source is reconciled; alert fires on drift.
6. **Frontend switch.** All three dashboards move to the API; the duplicated admin cards are collapsed (G9);
   the supplier dimension widgets are adapted or hidden (GB-D10). Acceptance: no demo data; gates 100.

**Acceptance:** dashboards are truthful and fast; gates 100.

### G7 — Support

**Goal:** users get help; operators answer in one inbox.

**Depends on:** G0; can run in parallel with G1–G6.

**Slices:** `support` (new), `files`, `identity` (operators), `messaging` (support conversation), `core/email`.

**Steps:**

1. **Domain and tables.** Ticket, message, attachment, author/status/system event, rating, assignee, priority,
   internal note, canned reply. Migration. Acceptance: lifecycle tests; isolation.
2. **User API.** List/create/read/reply/patch status/rating/unread; multipart attachments; auto-acknowledgement;
   reopen on reply; e-mail notification. Acceptance: S7 support flow; unread; attachments.
3. **Operator API.** Conversations list/detail, status/assignee/priority, reply/internal note, canned replies,
   5 s polling or push. Acceptance: one ticket store; internal notes invisible to user.
4. **Support conversation link.** The store/supplier messenger "Platform support" opens a support conversation;
   messages and ticket thread stay consistent. Acceptance: a message in either view appears in both.
5. **Frontend switch.** `features/support` and `features/admin-support` move to the API; mocks deleted.
   Acceptance: no mock; gates 100.

**Acceptance:** support works for both sides; gates 100.

### G8 — Retained collaboration adaptation

**Goal:** the existing Gorbusha collaboration slices work under Gorbusha accounts and the reduced product surface.

**Depends on:** G0. Runs in parallel with G1–G7.

**Slices:** `files`, `tasks`, `meetings`, `notes`, `calendar` (new), `mail` (new), `agent`, `studio`,
`billing` (plans), `connectors` (infrastructure).

**Steps:**

1. **Files.** Account scope, upload purposes, drop workspace sharing/knowledge quota, keep quota/Leo.
   Acceptance: file manager works in both panels; attachments of messaging/support/tasks work.
2. **Tasks.** Account boards shared by members; drop workspace projects/tasks; keep subtasks/comments/
   attachments/stickers/clocks; Jira only if confirmed; frontend `/v1/boards` mocks removed. Acceptance:
   supplier and store boards work; permissions; tenant isolation.
3. **Meetings.** Account rooms and `/store/meet` paths; keep chat/reactions/hands/recording/board/broadcasts;
   remove desktop-only routes; LiveKit integration tests. Acceptance: a store call and a supplier call work;
   recording lands in files; admin LiveKit works.
4. **Notes.** Recordings for meetings; restore `/app/notes/:id` or remove the link; keep write-up/share-link
   only if consumed; action items only if tasks integration is kept. Acceptance: a recording opens; notes
   ready; isolation.
5. **Calendar.** Account calendars/events/recurrence/attendees; meeting links; optional external sync behind
   connectors; both panels. Acceptance: create/move/delete event; meeting appears in meetings.
6. **Mail.** Provider decision (GB-D11); mailbox connection, folders, messages, labels, flags, attachments,
   reply/send, Leo insights; both panels. Acceptance: read/reply; attachments; isolation. If the owner
   excludes mail, remove the route and nav item with justification.
7. **Leo.** Account-aware context and tools (catalog/orders/messaging/accounts/analytics/files/tasks/meetings/
   notes/mail/support); remove workspace/hub/memory/proactive tools; approvals for writes; admin Leo.
   Acceptance: Leo answers about the account's orders/catalog and proposes a markup/order change with an
   approval; no cross-account data; tool errors are English codes.
8. **Studio/billing.** Keep AI models admin and Settings › Leo; unify the plan catalogue (GB-D8); settings
   billing/usage/invoices; admin finance; remove knowledge/frontier limits unless used. Acceptance: upgrade,
   settings billing, admin finance work on the API.
9. **Connectors.** Keep the OAuth core for mail/calendar/Jira; expose only used apps; no Settings › Connectors
   screen unless GB-D11 re-enables it. Acceptance: a mail/calendar grant works; disconnect revokes.

**Acceptance:** all retained screens work on the account tenancy; excluded Gorbusha features are deleted;
gates 100.

### G9 — Frontend adaptation release

**Goal:** the frontend stops using every mock and demo store for shipped backend slices; the contract changes
from G0–G8 are applied; no orphaned screen is left lying.

**Depends on:** each package (this package verifies the whole). **Blocks:** G10.

**Required changes (each justified in [06-DECISIONS.md](06-DECISIONS.md)):**

1. Account/team settings: real API, invitation acceptance, permission-aware navigation.
2. Catalog: API data source, sale price in the store market, server SQL/export for large sets, saved views.
3. Orders: one canonical status enum/projection, remove client price authority, handle `price_changed`/
   `stock_unavailable`, draft split feedback.
4. Sales: API data source, bot banner to Settings › API.
5. Messaging: API + WS client, remove the duplicate store, optimistic send, presence/read receipts.
6. API access: real API, account isolation, key management gated by permission.
7. Dashboards: real analytics, collapse the duplicated admin cards, adapt the unsupported supplier dimensions.
8. Notes: restore the route or remove the dead links.
9. Account › Messengers: remove or keep per GB-D11.
10. Delete orphaned slices and mocks; update `unserved-slices.ts`, docs, i18n, generated types.

**Acceptance:** `npm run typecheck`, `npm test`, `npm run build`, `npm run doctor -- --score` = 100; no mock
imported by a shipped slice; all routes work against `dev:api`; a production build contains no mocks.

### G10 — Production hardening and cutover

**Goal:** ready to run the marketplace in production.

**Depends on:** G0–G9.

**Steps:**

1. **Load and capacity.** Seed 2.5M listings, 1M orders/items, 10M sales; run market/order/messaging/API load
   tests; verify p95 targets; `EXPLAIN` gates; tune indexes/pools. Document the measured numbers.
2. **Security review.** Tenant isolation matrix, API key/webhook/SSRF/SQL console fuzzing, dependency audit,
   secret scanning, penetration checklist, rate-limit verification.
3. **Observability.** Dashboards, alerts, SLOs, runbooks; on-call escalation; debug switches.
4. **Backup/restore/DR.** PITR per home, S3 versioning, restore rehearsal, RPO/RTO verification.
5. **Deployment.** Compose production, NGINX, TLS, LiveKit/TURN, mail/Telegram/payments secrets, CI/CD,
   migrations, rollback.
6. **Operational runbooks.** Account onboarding/moderation, import failures, webhook failures, payment
   reconciliation, key compromise, data deletion, incident response.
7. **Cutover.** Data seed/import, smoke on staging, go/no-go, production smoke, rollback path.
8. **Post-launch.** First-week metrics, error budget, bottleneck audit, owner review.

**Acceptance:** the production checklist is signed off; the first marketplace transaction runs end to end;
gates 100; no open P0/P1.

## 6. Migration plan from the existing backend

| Existing | Action | Revision order |
|---|---|---|
| `identity` tables | Keep; add account fields only to the admin projection, not the person | after accounts |
| `organizations`, `memberships` | Rename/reshape to accounts/memberships; add profiles/invitations; drop projects/teams/grants/shares | G0, one revision or a short series |
| `org_id` columns in every slice | Rename to `account_id`; update RLS helpers and models | G0, per slice, expand-only |
| `files`, `tasks`, `meetings`, `notes` | Keep tables; change scope and drop workspace columns; backfill `account_id` from the person's primary account | G8, after accounts |
| `billing` plans/entitlements | New catalogue rows; keep payments; map the store plan | G8 |
| `agent` threads/runs/actions | Keep; add account context; remove excluded tools | G8 |
| `workspaces` projects/teams/shares/knowledge | Drop with a documented downgrade; no data migration (Gorbusha has no such data) | G0 |
| `memory`, `decisions` product tables | Drop or leave dormant; no routes; remove agent dependencies | G8 |
| `studio` prompts | Keep internal storage; remove admin routes/screen | G8 |
| `capture` | Remove from composition and routes | G0/G8 |
| Qdrant | Not deployed | G10 |

**Data safety:** take a backup before G0; run the migration on a copy; verify counts and FK integrity; keep a
working downgrade; never run against production from a test configuration.

## 7. Test strategy

| Layer | What it covers |
|---|---|
| Domain unit | Product key/category, markup precedence/prices, order state machine, reservations, permissions, API scopes, sale totals, support lifecycle, analytics formulas |
| Property-based | Markup monotonicity/non-negative prices, order transition graph acyclic, parser accepts/rejects, cursor stability, idempotency |
| Integration (PostgreSQL) | Migrations, RLS isolation per table, account policy, repository queries, concurrency (two orders on one listing), import worker, projections |
| Worker | TaskIQ retry/idempotency, webhook signature/retry, e-mail, cleanup, partition maintenance |
| HTTP contract | OpenAPI snapshot, generated TS types, error codes, status codes, pagination, permissions |
| WebSocket | Auth, ordering, dedup, reconnect gap, presence, cross-account rejection |
| Security | Tenant matrix, key hashing, SSRF, SQL console fuzz, secret scanning, dependency audit |
| Performance | Market at 2.5M listings, import 50k rows, order write, messaging sockets, dashboard reads |
| Frontend | Unit, architecture, i18n, API types, build, React Doctor 100 |

Test data is isolated per run; the test database is claimed by an advisory lock; cleanup returns the schema and
data to the initial state. Never run tests against `DATABASE_URL`.

## 8. Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Tenancy refactor breaks retained slices | High | High | G0 first; per-slice migration steps; isolation tests; feature flags; staging |
| Market query misses p95 at 2.5M listings | High | High | Materialized listings; covering/partial/trigram indexes; keyset pagination; EXPLAIN gates; load test |
| Price-list files vary wildly | High | Medium | Three strategies, column aliases, preview/validation, error report, fixtures from real files |
| Sales ingestion undefined | Medium | Medium | Decide GB-D5 before G3; start with API ingestion; bot second |
| Account onboarding undefined | Medium | High | Decide GB-D9; operator-created accounts first; no public registration until confirmed |
| Mail/calendar provider scope too large | High | Medium | Decide GB-D11; start with one provider or exclude; local calendar baseline |
| Frontend changes are underestimated | Medium | High | G9 checklist; one PR per slice; no mock left; React Doctor gate |
| API access becomes a public contract too early | Medium | Medium | Version `/v1/open`, contract tests, additive changes, staging |
| Data rename/migration error | Medium | High | Backup, copy rehearsal, expand-only, downgrade, schema test |
| LiveKit/meeting load | Low | Medium | Reuse Gorbusha meetings; cap participants; load test only if meetings grow |
| Operator is a single point | Medium | Medium | Runbooks, alerts, two edge nodes, PITR, on-call |

## 9. Open decisions to confirm before implementation

These are the blockers; details and recommendations are in [06-DECISIONS.md](06-DECISIONS.md).

1. **GB-D1** package rebrand `shosai` → `gorbusha`.
2. **GB-D2** accounts/tenancy, removal of workspaces and per-resource grants.
3. **GB-D3** catalogue/sale-price model and the store market.
4. **GB-D4** order lifecycle, price authority, reservations, cancellation rights.
5. **GB-D5** sales ingestion and scopes.
6. **GB-D6** API access permissions and webhook headers.
7. **GB-D7** retained collaboration scope and the notes route.
8. **GB-D8** plan catalogue and entitlements.
9. **GB-D9** account onboarding and moderation.
10. **GB-D10** dashboard dimensions, automation source, notifications.
11. **GB-D11** mail providers, messenger links, external integrations.
12. **GB-D12** data homes for Gorbusha.

## 10. First session

Start with **G0**. The first session should:

1. read this plan and [06-DECISIONS.md](06-DECISIONS.md);
2. confirm with the owner the G0 decisions that cannot be inferred (rebrand, tenancy, onboarding);
3. write the G0 step plan and the migration order;
4. implement step 1 (rebrand) and step 2 (accounts) as one vertical slice with tests;
5. run the gates, report, and wait for «Принято».

Do not start G1 until G0 is accepted and the frontend identity/team screens work on the API.
