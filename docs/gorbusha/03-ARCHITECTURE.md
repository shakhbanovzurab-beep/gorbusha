# Gorbusha — target architecture

- **Status:** target state for the backend. The product requirements come from the implemented frontend
  ([01-FUNCTIONAL_MAP.md](01-FUNCTIONAL_MAP.md)); the reusable infrastructure comes from Gorbusha
  ([02-SHOSAI_RECONCILIATION.md](02-SHOSAI_RECONCILIATION.md)). Open points are in
  [06-DECISIONS.md](06-DECISIONS.md).
- **Normative rule:** where this document and an implementation disagree, the implementation is wrong or this
  document is updated first, together with the decision that changed it.
- **Code layout:** `backend/src/gorbusha/` after the G0 rename. Until G0 lands, the existing
  `backend/src/shosai/` is the working tree and the mapping in §5 applies.
- **2026-12-09 — one EU data home:** production runs on one PostgreSQL cluster behind
  PgBouncer and one S3 bucket, both in the EU; the cutover is recorded in
  [ADR 0090](../adr/0090-one-eu-data-home.md). Production sets
  `GORBUSHA_ACTIVE_HOMES=eu`; the `Home` enum remains for old tokens and migrations.

## Diagram

```mermaid
flowchart LR
  subgraph Clients
    Supplier[Supplier cabinet<br/>/app]
    Store[Store cabinet<br/>/store]
    Admin[Operator panel<br/>/admin]
    External[External systems<br/>ERP · CRM · site · bot]
  end

  Edge[NGINX edge<br/>TLS · SPA · rate limits]
  API[FastAPI API<br/>api role]
  WS[WebSocket gateway<br/>messaging]
  Workers[TaskIQ workers<br/>import · webhooks · analytics]
  Scheduler[Scheduler]

  subgraph Slices
    Identity[identity]
    Accounts[accounts]
    Catalog[catalog]
    Orders[orders]
    Sales[sales]
    Messaging[messaging]
    APIAccess[api_access]
    Analytics[analytics]
    Files[files]
    Tasks[tasks]
    Meetings[meetings]
    Notes[notes]
    Calendar[calendar]
    Mail[mail]
    Support[support]
    Billing[billing]
    Agent[agent / Leo]
    Studio[studio]
  end

  PG_EU[(PostgreSQL EU home)]
  Valkey[(Valkey)]
  S3[(S3 EU bucket)]
  LiveKit[LiveKit]
  AI[AI providers]
  Pay[Payments]
  TG[Telegram]
  Providers[Mail / calendar providers]

  Supplier --> Edge
  Store --> Edge
  Admin --> Edge
  External --> Edge
  Edge --> API
  Edge --> WS
  API --> Slices
  WS --> Messaging
  Workers --> Slices
  Scheduler --> Workers
  Slices --> PG_EU
  Slices --> Valkey
  Slices --> S3
  Meetings --> LiveKit
  Agent --> AI
  Billing --> Pay
  APIAccess --> TG
  Mail --> Providers
  Calendar --> Providers
```

The marketplace loop is `catalog → orders → sales`; `accounts` is the tenancy root; `analytics` is a derived
read model; the retained collaboration slices sit beside the loop; `api_access` is the external boundary.

## 1. Product scope

| id | Capability | Priority |
|---|---|---|
| gr-1 | Supplier price-list import: XLSX/XLS/CSV, three file kinds, async parse, validation and error report | core |
| gr-2 | Supplier catalogue: canonical products, offers, categories, purchase price history | core |
| gr-3 | Markup rules, per-product overrides, sale prices and margin | core |
| gr-4 | Store market: supplier listings with sale prices, filters, comparison, stock | core |
| gr-5 | Purchase drafts: multi-supplier basket, quantity and delivery, split into supplier orders | core |
| gr-6 | Order lifecycle: supplier queue, status machine, reservations, timeline, cancellation | core |
| gr-7 | Store sales: channels, statuses, revenue/margin, ingestion from site/CRM/Telegram/API | core |
| gr-8 | Supplier and store messenger: 1:1 conversations, attachments, reactions, pins, read receipts, presence | core |
| gr-9 | Accounts and teams: supplier/store companies, memberships, job titles, permissions, invitations | core |
| gr-10 | API access: keys, scopes, rate limits, request log, signed webhooks, Telegram bot, playground, open API | core |
| gr-11 | Dashboards: supplier revenue/catalogue, store purchases, operator ecosystem | core |
| gr-12 | Support: user tickets and operator inbox | core |
| gr-13 | Plans, checkout, invoices and entitlements for suppliers and stores | core |
| gr-14 | Retained collaboration: files, tasks/kanban, video meetings, recordings/notes, calendar, mail | core |
| gr-15 | Leo: assistant with account-aware tools and approvals | core |
| gr-16 | Admin: accounts, ecosystem dashboard, finance, AI models, LiveKit, support | core |
| gr-17 | Notifications: in-app/email/Telegram for orders, support, webhook failures, low stock | next |
| gr-18 | Public onboarding: self-service supplier/store registration and plan purchase | next |
| gr-19 | Public marketplace pages and SEO | out of scope |
| gr-20 | Desktop/mobile native clients, live capture, voice translation | out of scope |

**Out of scope for this target:** Gorbusha workspaces/projects/hubs/knowledge/memory UI/proactive/team chats/
MCP/releases/telemetry/public site/desktop clients. See [02-SHOSAI_RECONCILIATION.md](02-SHOSAI_RECONCILIATION.md) §3.16.

## 2. Non-functional targets

| id | Axis | Target |
|---|---|---|
| nfr-1 | Availability | 99.9% per month for sign-in, catalogue reads and order writes. AI, mail and calendar provider outages degrade, do not stop the marketplace loop |
| nfr-2 | RPO | ≤ 5 min on database node loss; no acknowledged order, payment or API write lost on ordinary failover |
| nfr-3 | RTO | ≤ 1 h on server or database node loss; ≤ 4 h for data corruption or operator error |
| nfr-4 | Residency | Primary data of a person and an account stays in the account's home (RU or EU). Outside a home only the directory HMAC, user id and home id exist |
| nfr-5 | Scale | Design point 10 000 DAU, verified by calculation to 100 000 DAU (§11) |
| nfr-6 | API latency | Cabinet reads p95 ≤ 300 ms; market search p95 ≤ 500 ms; order write p95 ≤ 400 ms; message delivery p95 ≤ 300 ms server-side |
| nfr-7 | Import | 50 000-row workbook parsed and visible p95 ≤ 60 s; the UI never blocks on parsing |
| nfr-8 | Messaging | Message accepted and delivered to an online peer p95 ≤ 1 s; read receipt p95 ≤ 1 s |
| nfr-9 | Webhooks | First delivery attempt p95 ≤ 5 s after the event commits; failures retried three times with backoff |
| nfr-10 | Money | Zero double charges; the acquirer is acknowledged only after commit; one charge per order/renewal |
| nfr-11 | Isolation | No API response, dashboard, search or Leo answer contains another account's data |
| nfr-12 | API contract | External open API and webhooks are versioned, documented and backward compatible |
| nfr-13 | Audit | Order transitions, account blocks, team and key changes, refunds, admin actions are audited for 12 months |
| nfr-14 | Cost and operations | ≤ 100 000 ₽/month infrastructure at the design point; one operator; Docker Compose + managed services |
| nfr-15 | Deletion | Account deletion removes data from every store, revokes API keys, stops webhooks and bots, revokes grants |
| nfr-16 | Migration | Maintenance window ≤ 30 min; all schema changes reversible |

## 3. Actors and tenancy

### 3.1 Actors

- **Person** — one login, one home, profile and sessions.
- **Account** — a supplier or a store company. An account has a home, a status, a plan and a team.
- **Membership** — a person in an account with a job title and derived permissions.
- **API key** — a scoped machine principal of an account.
- **Operator** — a platform administrator, separate from account membership.
- **System** — workers, scheduler, webhook signer, Telegram bot.

### 3.2 Portal roles

`/v1/access/role` returns the roles a person can enter:

- `supplier` — the person has an active membership in at least one supplier account;
- `store` — the person has an active membership in at least one store account;
- `admin` — the person is an operator.

`home` is the home of the primary account; `role` is the first role in that order. The frontend guards use
this to route a person to `/app`, `/store` or `/admin`. A person with both supplier and store roles enters the
interface of the first role and can switch by URL; the backend resolves the account from the role and the
memberships, not from a client-supplied id.

### 3.3 Active account

- The request's account is the primary active membership of the requested portal role.
- When a person has several accounts of one kind, the client may send `X-Account-ID`; the server verifies the
  membership and rejects a foreign id. A switcher is a future frontend change; until then the primary account is
  used.
- The account id is never taken from the path as a grant. The path `{account}` in `/v1/api-access/{account}` is a
  **check**: it must equal the resolved account kind of the principal.

### 3.4 Permissions

| Permission | Allows |
|---|---|
| `cabinet` | Read the dashboard, catalogue, orders, conversations, files, tasks, meetings, calendar |
| `prices` | Supplier: import/replace/delete price lists, edit markup, saved views, SQL, exports, automation. Store: read the market and supplier directory |
| `orders` | Create drafts, send orders, change status where allowed, cancel, record/read sales |
| `billing` | Read billing, change plan, pay, download invoices |
| `team` | Invite/remove members, change job titles, manage API keys and integrations |

`head` has all permissions; `buyer` has `cabinet`, `prices`, `orders`; `analyst` has `cabinet`, `prices`;
`assistant` has `cabinet`, `orders`. The last head cannot leave; ownership transfer is an explicit action.

### 3.5 Account lifecycle

`pending` (created, not approved) → `active` (can trade) → `paused` (read-only, no new orders/keys) →
`frozen` (blocked by the operator; no access) → `closed` (deletion). A supplier also has a directory status
`verified|new`; a store has a moderation status. The exact onboarding and moderation flow is **open**
(GB-D9); the data model supports it.

### 3.6 Data homes

- A person has one home, chosen at registration (RU by default; EU for non-RU).
- An account has one home, fixed at creation (the creator's home or the contract's home).
- A person may join only accounts of their own home at launch. Cross-home membership is a future decision.
- A request opens its database transaction in the home of the active account; personal requests in the person's
  home. Workers take the home from the task payload.
- Files live in the bucket of the home that holds their pointer row.

## 4. Topology and process model

### 4.1 Components

| Component | Where | Responsibility |
|---|---|---|
| Edge (NGINX) | plane | TLS, static cabinet, rate limits, `/v1/*` and `/v1/ws/*` routing, `/store/*` and `/app/*` SPA fallback |
| API | plane | FastAPI: identity, accounts, catalog reads, orders, sales reads, messaging REST, support, billing, admin, analytics, files, tasks, meetings, notes, calendar, mail, agent admission |
| WS gateway | plane | `/v1/ws/messaging` (chat, read receipts, presence), meeting events if not handled by LiveKit, agent SSE is HTTP |
| Workers | plane | TaskIQ on Valkey Streams: price-list parsing, listing recompute, analytics projections, webhook delivery, e-mail, support notifications, cleanup, meeting post-processing |
| Scheduler | plane | Periodic jobs: daily rollups, stale imports, webhook retries, reservation expiry, token/secret rotation, retention |
| LiveKit | plane | Video rooms, egress, recording, room chat/board |
| PostgreSQL EU | EU | The one source of truth: accounts, business data, directory and platform tables |
| Valkey | EU | Task streams, locks, rate limits, WS state, presence, idempotency caches |
| Redis cache | plane | LRU cache only; losing it is harmless |
| S3 EU | EU | Price-list files, attachments, avatars, recordings, mail attachments, exports |
| AI providers | external | OpenRouter (Leo), embeddings only if mail/Leo search needs them; reached from the plane |
| Payments | — | None connected: stores pay the platform's owner in cash ([ADR 0123](../adr/0123-stores-pay-in-cash-and-access-follows-the-account.md)) |
| Telegram | external | Bot API for API access and support notifications |
| Mail providers | external | IMAP/SMTP or provider APIs through `connectors` |
| Observability | plane | Prometheus, Loki, Tempo, Grafana, Alertmanager |

Qdrant is **not** part of the target: Gorbusha has no knowledge base or vector search in scope. If mail/Leo
search later needs embeddings, use PostgreSQL `pgvector` in the home rather than a new service.

### 4.2 Process roles

One image, one application, four roles:

- `api` — serves HTTP and the messaging WS; pool 10 for the EU home;
- `ws` — optional split of the WS gateway if messaging load grows; pool 10;
- `workers` — all queues; pool 5 for the EU home;
- `scheduler` — one process, enqueues only; pool 2.

The `api` role may serve the messaging WS initially, because the WS load is small compared with Gorbusha's audio
capture. Split it when concurrent sockets exceed 5 000 or when a deploy needs independent restarts.

## 5. Code layout and slices

```
backend/src/gorbusha/
  core/                 reusable infrastructure (from Gorbusha)
  features/
    identity/           person, auth, sessions, profile, consents, export/deletion
    accounts/           supplier/store accounts, memberships, invitations, permissions, plans
    catalog/            vendors, price lists, imports, products, offers, markups, listings, SQL, exports
    orders/             drafts, orders, events, reservations, projections
    sales/              store sales, channels, ingestion
    messaging/          conversations, messages, attachments, reactions, presence, WS
    api_access/         keys, scopes, logs, webhooks, Telegram, playground, open API
    analytics/          read models for supplier/store/ecosystem dashboards
    files/              files, folders, uploads, quota, held objects
    tasks/              boards, cards, tasks, comments, attachments, clocks
    meetings/           LiveKit rooms, calls, chat, recording, broadcasts, board
    notes/              recorded sessions, transcripts, write-ups, share links
    calendar/           calendars, events, recurrence, attendees
    mail/              mailboxes, threads, labels, drafts, insights
    support/            tickets, operator inbox, canned replies
    billing/            plans, payments, invoices, entitlements, usage
    agent/              Leo threads, runs, actions, tools, approvals
    studio/             model catalogue, defaults, role assignments
    alerting/           business events to the operator's Telegram
  composition/          explicit slice list, metadata, ports, process wiring
  entrypoints/          api, ws, workers, scheduler, CLI
  migrations/           one Alembic history for the EU home
```

### 5.1 Slice card format

Each slice has: **scope**, **owns** (tables), **routes**, **depends on** (contracts), **emits**, **permissions**,
**Leo tools**, **account data handler**. The cards are in §6.

### 5.2 Dependency rules

- `entrypoints → composition → features → core`; never upward.
- A slice imports another slice only through its `contracts` module/package (`import-linter`).
- `features.<slice>.domain` imports no framework, driver, HTTP client, telemetry or AI SDK.
- `core.kernel` imports no framework, driver, client or telemetry.
- No slice reaches into another slice's tables or infrastructure.

### 5.3 Naming map

| Gorbusha concept | Gorbusha name | Target |
|---|---|---|
| person | user | `identity.users` |
| account | organization/workspace | `accounts.accounts` |
| membership | membership | `accounts.memberships` |
| account id | `org_id` | `account_id` (rename in G0) |
| supplier account | — | `accounts.kind = supplier` |
| store account | — | `accounts.kind = store` |
| upstream vendor | — | `catalog.vendors` |
| listing | — | `catalog.market_listings` |
| purchase order | — | `orders.orders` |
| conversation | — | `messaging.conversations` |
| API key | — | `api_access.api_keys` |

## 6. Slice cards

### 6.1 `identity` (reuse)

- **Scope:** person, auth, sessions, refresh, password, social, e-mail verification/reset, profile, avatar,
  time zone, consents, devices, export, deletion, operator session, home routing, directory, `/v1/access/role`.
- **Owns:** `users`, `directory_entries`, `refresh_sessions`, `password_reset_tokens`, `login_events`,
  `user_identities`, `user_consents`, `data_export_jobs`, `account_deletions`, `home_transfers`,
  `operator_audit_events`.
- **Routes:** `/v1/auth/*`, `/v1/me*`, `/v1/access/role`, `/v1/admin/session`, `/v1/admin/users*` (base).
- **Depends on:** accounts (memberships for roles), billing (plan summary in `/me`).
- **Emits:** `identity.account.registered`, `.deleted`, `.blocked`, `.sessions.revoked`, `.consent.changed`.
- **Leo tools:** account profile.

### 6.2 `accounts` (adapt of `workspaces`)

- **Scope:** supplier/store accounts, company profiles, status, plan link, memberships, job titles, permissions,
  invitations, ownership transfer, account audit, account deletion, portal role resolution, admin account
  directory.
- **Owns:** `accounts`, `supplier_profiles`, `store_profiles`, `memberships`, `account_invitations`,
  `account_audit_events`.
- **Routes:** `/v1/account`, `/v1/account/team`, `/v1/account/team/invitations`,
  `/v1/account/invitations/{token}` (accept), `/v1/admin/accounts*`.
- **Depends on:** identity (person, e-mail), billing (plan/entitlements).
- **Emits:** `accounts.account.created`, `.status_changed`, `.deleted`, `accounts.member.invited`, `.joined`,
  `.removed`, `.role_changed`.
- **Permissions:** `team` for membership; `head` for ownership transfer; operator for status.
- **Leo tools:** read account profile, read team.

### 6.3 `catalog`

- **Scope:** upstream vendors, price lists and imports, canonical products, offers, price history, categories,
  markup rules/overrides, sale prices, market listings, saved views, restricted SQL, exports, automation
  settings/runs, catalogue analytics inputs.
- **Owns:** `vendors`, `price_lists`, `price_list_imports`, `catalog_products`, `product_offers`,
  `markup_rules`, `markup_overrides`, `market_listings`, `catalog_views`, `catalog_automation`,
  `catalog_runs`.
- **Routes:** `/v1/catalog/price-lists*`, `/v1/catalog/products`, `/v1/catalog/products/{key}`,
  `/v1/catalog/market`, `/v1/catalog/market/{key}`, `/v1/catalog/markup-rules*`,
  `/v1/catalog/products/overrides`, `/v1/catalog/products/{key}/override`, `/v1/catalog/views*`,
  `/v1/catalog/query`,
  `/v1/catalog/exports*`, `/v1/catalog/automation*`.
- **Depends on:** accounts (owner), files (uploaded objects), billing (limits), core tasks/events.
- **Emits:** `catalog.price_list.updated`, `catalog.price.changed`, `catalog.stock.changed`,
  `catalog.markup.changed` (its own consumer rebuilds the listings, [ADR 0114](../adr/0114-trade-integrity.md)).
- **Permissions:** `prices` for supplier; `cabinet`/`prices` for store reads.
- **Leo tools:** search products/offers, explain price, apply markup (write), list price lists.

### 6.4 `orders`

- **Scope:** purchase drafts, split into orders, canonical lifecycle, order items, events, reservations,
  number sequence, supplier and store projections, open API order routes.
- **Owns:** `order_drafts`, `draft_items`, `orders`, `order_items`, `order_events`, `stock_reservations`,
  `order_sequences`.
- **Routes:** `/v1/orders`, `/v1/orders/{id}`, `/v1/orders/drafts*`, `/v1/orders/{id}/status`,
  `/v1/orders/{id}/events`.
- **Depends on:** accounts (store/supplier), catalog (listing price/stock), messaging (write link), analytics
  (events), core idempotency/events.
- **Emits:** `orders.order.created`, `.status_changed`, `.cancelled`, `.delivered`.
- **Permissions:** `orders`.
- **Leo tools:** list/read orders, change status (write), create a draft from a request (write).

### 6.5 `sales`

- **Scope:** store sales, items, channels, statuses, cost/margin, external id, bot username, manager, ingestion,
  read model.
- **Owns:** `sales`, `sale_items`.
- **Routes:** `/v1/sales`, `/v1/sales/{id}`, `POST /v1/open/sales` (scope `sales:write`),
  `GET /v1/open/sales` (scope `sales:read`).
- **Depends on:** accounts (store), api_access (open scopes), analytics.
- **Emits:** `sales.sale.recorded`, `.refunded`.
- **Permissions:** `orders` for store reads; `orders:write`/`sales:write` for API ingestion.
- **Leo tools:** read sales summary.

### 6.6 `messaging`

- **Scope:** 1:1 account conversations, support conversations, messages and attachments, replies, forwards,
  edits, deletes, reactions, pins, blocks, read receipts, presence, WebSocket.
- **Owns:** `conversations`, `conversation_reads`, `messages`, `message_attachments`, `message_reactions`,
  `conversation_pins`, `conversation_blocks`.
- **Routes:** `/v1/conversations`, `/v1/conversations/{id}`, `/v1/conversations/{id}/messages*`,
  `WS /v1/ws/messaging`, `/v1/uploads` through files.
- **Depends on:** accounts, files, support (support conversations), core events/tasks/kv.
- **Emits:** `messaging.message.sent`, `.read`, `.conversation.blocked`.
- **Permissions:** `cabinet`.
- **Leo tools:** summarize conversation, draft/send reply (write).

### 6.7 `api_access`

- **Scope:** API keys, scopes, rate limits, request log, webhook endpoints/deliveries, Telegram bot,
  playground, open API surface, account isolation.
- **Owns:** `api_keys`, `api_request_logs`, `webhook_endpoints`, `webhook_deliveries`,
  `telegram_connections`.
- **Routes:** `/v1/api-access/{account}/*`, `/v1/open/*`, `/v1/telegram/webhook/{account}`.
- **Depends on:** accounts, catalog, orders, sales, core idempotency/kv/events/tasks/crypto.
- **Emits:** none product-facing; writes deliveries and logs.
- **Permissions:** `team` for key/webhook management (recommended); open API scopes for machine calls.
- **Leo tools:** none.

### 6.8 `analytics`

- **Scope:** read models for supplier dashboard, store dashboard, operator ecosystem; daily account metrics,
  ecosystem metrics, order funnel, top lists, catalogue health, margin.
- **Owns:** `analytics_account_daily`, `analytics_ecosystem_daily`, `analytics_order_funnel`,
  `analytics_catalog_health`, `analytics_projection_state`.
- **Routes:** `/v1/analytics/dashboard`, `/v1/analytics/store`, `/v1/admin/analytics/ecosystem`.
- **Depends on:** orders, catalog, sales, accounts; consumes their events and rebuilds from source.
- **Emits:** none.
- **Permissions:** `cabinet`; operator for ecosystem.
- **Leo tools:** read dashboard numbers.

### 6.9 `files` (reuse + account scope)

- **Scope:** files/folders, presigned uploads, downloads, previews, storage quota, "use with Leo", held objects.
- **Owns:** `storage_files`, `uploads`, `held_objects`, `file_folders`.
- **Routes:** `/v1/files*`, `/v1/me/uploads*`.
- **Depends on:** accounts, billing (storage), core storage.
- **Emits:** `files.uploaded`, `.deleted`, `.leo_use_changed`.
- **Permissions:** `cabinet`.
- **Leo tools:** search/read files, set use-with-Leo, move/delete (write).

### 6.10 `tasks` (reuse + account boards)

- **Scope:** one task store, account boards, columns, cards, order, subtasks, comments, attachments, stickers,
  stopwatch/timer, filters.
- **Owns:** `boards`, `board_columns`, `tasks`, `task_placements`, `task_subtasks`, `task_comments`,
  `task_attachments`, `stickers`, `task_sticker_values`, `task_clock_spans`.
- **Routes:** `/v1/boards*`, `/v1/tasks*`.
- **Depends on:** accounts, files, meetings/notes (action items if kept), billing (limits).
- **Emits:** `tasks.task.assigned`, `.completed`, `.deleted`.
- **Permissions:** `cabinet`; `orders` for procurement boards (optional).
- **Leo tools:** search/list boards, create/update/complete/move (write).

### 6.11 `meetings` (reuse + account scope)

- **Scope:** LiveKit rooms, calls, participants, join links, room chat, reactions, hands, recording, board,
  broadcasts.
- **Owns:** `rooms`, `room_calls`, `room_bans`, `room_chat_messages`, `room_tracks`, `room_recordings`,
  `room_whiteboards`, `streams*`.
- **Routes:** `/v1/meetings/*`, `/v1/livekit/webhook`, `/v1/admin/livekit/*`.
- **Depends on:** accounts, files, notes, billing (participants/recording), calendar (scheduled rooms).
- **Emits:** `meetings.room.started`, `.ended`, `.recording.ready`.
- **Permissions:** `cabinet`.
- **Leo tools:** list live calls, start/end (write).

### 6.12 `notes` (reuse for recordings)

- **Scope:** recorded sessions, transcripts, write-ups, findings, share links, processing runs; the meeting
  page that `/app/meetings` links to.
- **Owns:** `sessions`, `transcript_segments`, `meeting_speakers`, `meeting_participants`, `meeting_notes`,
  `meeting_findings`, `meeting_processing_runs`, `meeting_result_shares`.
- **Routes:** `/v1/notes/*`, `/v1/me/sessions/*`, `/v1/me/runs/{id}`, `/v1/shared/{token}`.
- **Depends on:** files, accounts, billing (minutes), agent (write-up), tasks (action items if kept).
- **Emits:** `notes.meeting.ended`, `.notes_ready`, `.deleted`.
- **Permissions:** `cabinet`.
- **Leo tools:** search/read notes, regenerate (write).

### 6.13 `calendar`

- **Scope:** account calendars, events, recurrence, attendees, conference links, focus blocks, meeting links.
- **Owns:** `calendars`, `calendar_events`, `calendar_recurrences`, `calendar_attendees`,
  `calendar_external_links`.
- **Routes:** `/v1/calendar/events*`.
- **Depends on:** accounts, meetings (room links), connectors (optional external sync).
- **Emits:** `calendar.event.created`, `.changed`, `.cancelled`.
- **Permissions:** `cabinet`.
- **Leo tools:** search/find free time, create/update/cancel (write).

### 6.14 `mail`

- **Scope:** mailbox accounts, folders, messages, threads, labels, flags, attachments, drafts, reply/send,
  Leo insights.
- **Owns:** `mailboxes`, `mail_threads`, `mail_messages`, `mail_labels`, `mail_message_labels`, `mail_drafts`,
  `mail_insights`.
- **Routes:** `/v1/mail/*`.
- **Depends on:** accounts, connectors (provider), files (attachments), agent (insights).
- **Emits:** `mail.received`, `mail.insight_ready`.
- **Permissions:** `cabinet`.
- **Leo tools:** search/read, draft/archive/send (write, approval).

### 6.15 `support`

- **Scope:** user tickets, operator conversations, messages, attachments, statuses, rating, assignee, priority,
  internal notes, canned replies, e-mail notification.
- **Owns:** `tickets`, `ticket_messages`, `ticket_attachments`, `canned_replies`.
- **Routes:** `/v1/support/*`, `/v1/admin/support/*`.
- **Depends on:** accounts, files, identity (operators), e-mail, messaging (support conversation link).
- **Emits:** `support.replied`, `support.resolved`.
- **Permissions:** `cabinet` for users; operator for admin.
- **Leo tools:** create/list my tickets.

### 6.16 `billing` (adapt)

- **Scope:** plan catalogue, prices, subscriptions, payments, refunds, invoices, promo codes, entitlements,
  usage, checkout, sales inquiry, admin finance.
- **Owns:** `plans`, `subscriptions`, `transactions`, `auto_charge_attempts`, `invoices`, `payment_methods`,
  `usage_events`, `promo_codes`, `payment_routes`.
- **Routes:** `/v1/billing/*`, `/v1/settings/billing`, `/v1/settings/usage`, `/v1/admin/billing*`,
  `/v1/admin/plans*`, `/v1/admin/promo-codes*`.
- **Depends on:** accounts, identity, payments, e-mail.
- **Emits:** `billing.payment.succeeded`, `.refunded`, `.subscription.changed`.
- **Permissions:** `billing`; operator for admin.
- **Leo tools:** plan/usage summary.

### 6.17 `agent` (Leo)

- **Scope:** threads, runs, SSE streaming, action gateway, approvals, tools, skills, admin Leo.
- **Owns:** `agent_threads`, `agent_messages`, `agent_runs`, `agent_actions`, `agent_audit`, `agent_clarifications`, `agent_run_progress`.
- **Routes:** `/v1/agent/*` (including clarification answers), `/v1/admin/agent/*`.
- **Depends on:** studio (models/prompts), catalog/orders/messaging/accounts/files/tasks/meetings/notes/mail/
  support/analytics contracts.
- **Emits:** `agent.action.executed`.
- **Permissions:** signed-in person; account context.
- **Leo tools:** the account-aware toolsets listed in each slice.

### 6.18 `studio` (partial)

- **Scope:** model catalogue, defaults, role assignments, model pricing, admin AI models.
- **Owns:** `models_registry`, `model_defaults`, `model_role_assignments`.
- **Routes:** `/v1/studio/models`, `/v1/admin/ai-models*`.
- **Depends on:** AI providers, billing (model limits if kept).
- **Emits:** `studio.model.disabled`.
- **Permissions:** signed-in; operator for admin.
- **Leo tools:** none.

### 6.19 `alerting` (reuse)

- **Scope:** business events to the operator's Telegram through Alertmanager, without personal data.
- **Routes:** none.
- **Depends on:** outbox, Telegram.
- **Emits:** none.

## 7. Data model

All tables live in the EU home after ADR 0090. `account_id` is the tenancy key on account resources; `user_id` on personal rows.
Timestamps are `timestamptz` UTC; calendar days keep their day in the person's zone; daily/monthly totals use
the business zone (`Europe/Moscow`).

### 7.1 Accounts and identity

| Table | Key columns and rules |
|---|---|
| `users` | person, home, email, password hash, names, avatar, language, timezone, country, state, version |
| `directory_entries` | `email_hmac` PK, `user_id`, home, state (EU home only) |
| `refresh_sessions`, `login_events`, `user_identities`, `user_consents` | identity reuse |
| `accounts` | `id`, `kind supplier|store`, `name`, `legal_name`, `city`, `address`, `contact_name`, `phone`, `email`, `status`, `plan_id`, `home`, `since`, `created_at`, `updated_at` |
| `supplier_profiles` | `account_id` PK, `specialization`, `description`, `rating`, `delivery_days`, `min_order`, `tags`, `directory_status verified|new` |
| `store_profiles` | `account_id` PK, `profile`, `moderation_status` |
| `memberships` | `id`, `account_id`, `user_id`, `job_title head|buyer|analyst|assistant`, `is_owner`, `state active|invited|removed`, unique `(account_id, user_id)` |
| `account_invitations` | `id`, `account_id`, `email`, `job_title`, `token_hash`, `expires_at`, `accepted_at`, `invited_by` |
| `account_audit_events` | append-only, monthly partitions, 12 months |

### 7.2 Catalog

| Table | Key columns and rules |
|---|---|
| `vendors` | `id`, `account_id`, `name`, `normalized_name`, unique `(account_id, normalized_name)` |
| `price_lists` | `id`, `account_id`, `vendor_id`, `kind price|preorder|stock`, `file_name`, `file_key`, `file_size`, `comment`, `status processing|ready|failed`, `items_count`, `error_code`, `uploaded_at`, `processed_at` |
| `price_list_imports` | `id`, `price_list_id`, `status`, `stats`, `errors`, `started_at`, `finished_at` |
| `catalog_products` | `id`, `account_id`, `key` (brand + normalized name), `name`, `brand`, `storage`, `category`, `created_at`, `updated_at`, unique `(account_id, key)` |
| `product_offers` | `id`, `account_id`, `product_id`, `price_list_id`, `vendor_id`, `price`, `place_kind country|category`, `place_code`, `place_emoji`, `stock`, `sku`, `uploaded_at`; indexes `(account_id, product_id, price)`, `(account_id, sku)` |
| `market_listings` | `id`, `account_id`, `product_id`, `best_offer_id`, `purchase_price`, `sale_price`, `stock`, `sku`, `category`, `currency`, `updated_at`, unique `(account_id, product_id)`; indexes `(category, sale_price)`, `(sale_price)`, trigram on name/brand, `(account_id)` |
| `markup_rules` | `id`, `account_id`, `scope all|category|vendor|product`, `target`, `kind percent|fixed`, `value`, `active`, `priority` |
| `markup_overrides` | `account_id`, `product_id`, `kind`, `value`, updated |
| `catalog_views` | `id`, `account_id`, `user_id`, `name`, `filters`, `sort`, `system` |
| `catalog_automation` | `account_id` PK, `auto_update`, `schedule`, `recalc`, `new_items`, `notify`, `threshold`, `notify_new_vendors` |
| `catalog_runs` | `id`, `account_id`, `at`, `action`, `ok`, `detail` |

**Product identity.** The key is `brand|normalize(name)` where normalize is trim, collapse whitespace,
lowercase. The category classifier is a backend domain function. Offers from every price list of the supplier
merge into one product; the cheapest offer is the best purchase; the listing uses it.

**Price history.** Offers are kept per price list version for 12 months in monthly partitions; older versions
are archived to S3 and removed. The product sheet's history reads the last 12 months.

**Sale price.** A percentage markup rounds the final price up to the nearest 50 roubles
(ending in 00 or 50): `ceil(purchase * (1 + percent/100) / 50) * 50`; a fixed rule is
`round_half_up(purchase + fixed)`; minimum 0, integer rubles. Zero percent leaves the whole-rouble
price unchanged. Precedence: override → product rule → category rule → vendor rule → all rule;
highest priority within one scope.

### 7.3 Orders and sales

| Table | Key columns and rules |
|---|---|
| `order_drafts` | `id`, `store_account_id`, `number`, `status draft|split`, `created_by`, `comment`, `created_at`, `updated_at` |
| `draft_items` | `id`, `draft_id`, `listing_id`, `product_key`, `supplier_account_id`, `name`, `sku`, `quantity 1..9999`, `unit_price`, `added_at` |
| `orders` | `id`, `number`, `store_account_id`, `supplier_account_id`, `status`, `payment_status`, `delivery_kind`, `comment`, `expected_at`, `created_at`, `sent_at`, `confirmed_at`, `packed_at`, `shipped_at`, `delivered_at`, `cancelled_at`, `total_amount`, `currency`, `parent_draft_id` |
| `order_items` | `id`, `order_id`, `listing_id`, `product_key`, `name`, `sku`, `quantity`, `unit_price`, `line_total` |
| `order_events` | `id`, `order_id`, `status`, `at`, `actor_user_id`, `comment` |
| `stock_reservations` | `id`, `order_id`, `listing_id`, `quantity`, `state active|released|consumed`, `created_at`, `closed_at` |
| `order_sequences` | the EU sequence for `ЗК-#####` |
| `sales` | `id`, `store_account_id`, `number`, `at`, `channel telegram|site|retail|api`, `customer`, `status paid|pending|refunded`, `bot_username`, `manager_user_id`, `total_amount`, `cost_amount`, `currency`, `external_id`, unique `(store_account_id, external_id)` |
| `sale_items` | `id`, `sale_id`, `sku`, `name`, `quantity`, `price`, `cost` |

**Order invariants:** one supplier per order; a draft may have many; a split is atomic; the store cannot set a
price other than the current listing; a reservation exists for every sent order line until released/consumed;
the status graph in §8.3 is enforced in the database and the application.

### 7.4 Messaging

| Table | Key columns and rules |
|---|---|
| `conversations` | `id`, `kind supplier_store|support`, `supplier_account_id`, `store_account_id`, `support_ticket_id`, `created_at`, `last_message_at`, unique pair for supplier/store |
| `conversation_reads` | `(conversation_id, user_id)` PK, `last_read_seq` |
| `messages` | `id`, `conversation_id`, `seq` (gapless per conversation), `sender_account_id`, `sender_user_id`, `kind text|image|video|document|audio|video_note|location`, `body` JSONB, `reply_to_id`, `forwarded_from`, `edited_at`, `deleted_at`, `created_at` |
| `message_attachments` | `id`, `message_id`, `file_id`, `kind`, `name`, `size`, `duration`, `width`, `height` |
| `message_reactions` | `(message_id, user_id)` PK, `emoji` |
| `conversation_pins` | `(conversation_id, message_id)` PK, `pinned_by` |
| `conversation_blocks` | `(blocker_account_id, blocked_account_id)` PK |

`seq` is assigned inside the conversation's row lock; a reconnect asks for messages after the last seq. Text
is limited (e.g. 10 000 characters); attachments are files with a purpose. Presence is Valkey only.

### 7.5 API access

| Table | Key columns and rules |
|---|---|
| `api_keys` | `id`, `account_id`, `name`, `prefix`, `secret_hash`, `environment live|test`, `scopes`, `status active|revoked|expired`, `created_at`, `last_used_at`, `expires_at`, `rate_limit_per_minute`, `request_count` |
| `api_request_logs` | monthly partitions, `account_id`, `key_id`, `at`, `method`, `path`, `status`, `duration_ms`, `error_code`, `request_id`, `ip`; retention 90 days |
| `webhook_endpoints` | `id`, `account_id`, `url`, `description`, `events`, `enabled`, `secret_ciphertext`, `secret_prefix`, `created_at`, `last_delivery_at`, `failure_count` |
| `webhook_deliveries` | `id`, `endpoint_id`, `event`, `at`, `status delivered|failed|pending`, `response_status`, `duration_ms`, `attempts` |
| `telegram_connections` | `account_id` PK, `status`, `bot_username`, `token_ciphertext`, `token_prefix`, `webhook_secret_ciphertext`, `chat_id`, `events`, `mode webhook|polling`, `last_update_at` |

API keys are high-entropy random secrets. Store `SHA-256(secret)` (or HMAC with a server pepper) and the
prefix; constant-time compare. A secret is shown once. Webhook and Telegram secrets are encrypted with core's
Fernet key ring.

### 7.6 Analytics

| Table | Key columns |
|---|---|
| `analytics_account_daily` | `account_id`, `day`, `orders`, `revenue`, `purchases`, `average_order`, `margin`, `catalog_products`, `out_of_stock`, `fresh_at` |
| `analytics_ecosystem_daily` | `day`, `stores`, `suppliers`, `orders`, `amount`, `catalog_products`, `out_of_stock`, `attention` |
| `analytics_order_funnel` | `account_id`, `day`, `status`, `count`, `amount` |
| `analytics_catalog_health` | `account_id`, `day`, `products`, `in_stock`, `out_of_stock`, `no_stock`, `last_import_at` |
| `analytics_projection_state` | `name`, `cursor`, `updated_at` |

Every row is derived. A rebuild from source is a supported operation.

### 7.7 Retained slices

Reuse the Gorbusha tables with `account_id` instead of `org_id`, and remove the workspace/project/share columns:
`files`, `tasks`, `meetings`, `notes`, `calendar`, `mail`, `support`, `billing`, `agent`, `studio`. The
migration list is in [05-BACKEND_PLAN.md](05-BACKEND_PLAN.md) §6.

## 8. Interfaces

### 8.1 HTTP conventions

- Base `/v1`; JSON; snake_case.
- Error envelope: `{"error": {"code", "request_id", ...}, "detail": ...}` (ADR 0008 compatible).
- Collections: `{items, next_cursor}`; `limit` 1–100 (or a declared bound); foreign cursor 422.
- Unsafe retryable writes: `Idempotency-Key`; the key and request fingerprint go to the effect-key ledger; a
  retry returns the stored outcome; the same key with another request is 422.
- Status codes: 200 read, 201 create, 202 accepted/async, 204 delete/no content, 400 malformed, 401 auth,
  403 permission/scope, 404 absent/unreadable, 409 conflict/state, 422 validation, 429 rate limit, 503
  dependency unavailable.
- Optimistic concurrency: `version`/`revision` where a lost update matters (boards, catalog views, drafts).
- Time: timestamps `Z`; dates `YYYY-MM-DD`; money integer minor units (kopecks) with currency `RUB`.

### 8.2 Authentication

- Browser: bearer access token in memory + refresh cookie `HttpOnly`, `SameSite`, CSRF header; existing
  identity flow.
- API keys: `Authorization: Bearer sk_...`; scope check before data read; rate limit before handler.
- WebSocket: bearer token in the first frame or a short-lived ticket from `POST /v1/ws/tickets`; the server
  validates the principal and the account.
- Operator: identity operator session cookie; admin routes require it and write an audit event.

### 8.3 Order state machine

```
draft ──send──> sent ──accept──> processing ──pack──> packed ──ship──> shipped ──deliver──> delivered
  │              │                  │                  │                 │
  └─delete       └──cancel──────────┴────cancel────────┴────cancel───────┘ (not after delivered)
```

- Supplier transitions: `sent→processing`, `processing→packed`, `packed→shipped`, `shipped→delivered`.
- Store transitions: `shipped→delivered` (receive).
- Cancellation: supplier before `delivered`; store before `shipped` (recommended; confirm GB-D4).
- Every transition is a conditional update `WHERE status = expected`; a mismatch is `409 order_status_changed`.
- The same transition from a retried request is idempotent (returns the current order).

### 8.4 Messaging protocol

`WS /v1/ws/messaging` frames:

Client → server: `hello {token, account_id?}`, `subscribe {conversation_id, after_seq}`,
`send {conversation_id, client_id, content}`, `read {conversation_id, seq}`, `typing {conversation_id}`,
`ping`.
Server → client: `hello {user_id, account_id}`, `message {conversation_id, message}`, `read {conversation_id,
user_id, seq}`, `presence {account_id, online}`, `typing`, `error {code}`, `pong`.

- `client_id` deduplicates a retried send.
- The server assigns `seq` and persists before acknowledging.
- Offline delivery is the REST history from `after_seq`; the WS is an accelerator, not the source of truth.
- Presence is Valkey with a TTL; a disconnect removes it.

### 8.5 Open API and webhooks

See [04-API_CONTRACTS.md](04-API_CONTRACTS.md) §6–§8. Headers are `X-Gorbusha-Event`,
`X-Gorbusha-Delivery`, `X-Gorbusha-Signature`; the signature is `HMAC-SHA256(secret, "<t>.<body>")`. (The
frontend docs currently say `X-Gorbusha-*`; the target renames them because there are no external consumers yet.)

### 8.6 File uploads

- `POST /v1/me/uploads` + presigned multipart; `POST …/complete`; download through a signed URL.
- Purposes: `price_list`, `message_attachment`, `support_attachment`, `mail_attachment`, `task_attachment`,
  `avatar`, `meeting_recording`, `export`.
- Size/type limits per purpose; virus scanning is an operational decision (not in the frontend).

## 9. Critical flows

### 9.1 Price-list import

1. Client uploads a file to S3 and calls `POST /v1/catalog/price-lists` with vendor, kind, comment, object key.
2. API validates the object ownership and size, creates `price_lists` in `processing`, enqueues
   `catalog.parse_price_list`.
3. Worker downloads the object, chooses the parser strategy by kind, parses rows with `python-calamine`
   (xlsx/xls) or the CSV reader, normalizes, validates, upserts products/offers, recomputes listings, writes
   stats/errors, marks `ready|failed`.
   The write takes the supplier's catalogue lock ([ADR 0114](../adr/0114-trade-integrity.md)); a run whose
   file was replaced meanwhile writes nothing, and `catalog.recover_jobs` finds a lost task.
4. Outbox events `catalog.price_list.updated` and per-changed-product events; analytics projection.
5. The API list endpoint shows status and counts; the catalogue reads the new offers.

### 9.2 Market query

1. Store requests `/v1/catalog/market` with filters/sort/cursor.
2. API queries `market_listings` joined to `accounts`/`supplier_profiles` under the store's account scope,
   filters active suppliers, uses keyset pagination and covering indexes.
3. Price is the sale price; purchase price and markup are never selected.
4. Facets (categories, suppliers) are a separate endpoint or a bounded aggregate; no full scan per request.

### 9.3 Draft to orders

1. Store adds a listing to the draft: `POST /v1/orders/drafts/{id}/items` or creates a draft.
2. Server snapshots name/SKU/price from the listing; checks quantity and stock; returns the draft with
   per-supplier groups.
3. On send: lock the draft, revalidate every listing (price/stock/active), reserve stock, create one order per
   supplier, copy items, write events, delete/mark the draft, emit `orders.order.created`.
4. The store sees the orders; each supplier sees only its own.

### 9.4 Order status

1. Supplier calls `PATCH /v1/orders/{id}/status {status, expected_status}`.
2. Server locks the order, checks the role, the transition and the reservation, updates the status/timestamp,
   writes `order_events`, emits `orders.order.status_changed`, updates analytics.
3. Cancellation releases reservations; delivery consumes them and decrements stock.

### 9.5 Sales ingestion

1. Store's site/CRM calls `POST /v1/open/sales` with `Idempotency-Key` and `external_id`.
2. API authenticates the key, checks `sales:write`, validates items/prices, upserts by `(store_account_id,
   external_id)`, emits `sales.sale.recorded`.
3. Telegram bot calls the same internal service; the bot username is stored.
4. Analytics and the sales screen read the stored sale.

### 9.6 Messaging

1. Sender POSTs a message or sends over WS; the API checks the conversation membership, the block, the
   content, stores the message with the next `seq`, writes attachments, emits `messaging.message.sent`.
2. WS publishes to the conversation topic and to the recipient's account topic; presence is updated.
3. Recipient reads; `read` updates `conversation_reads`; the sender gets a receipt.
4. The message is in REST history regardless of WS delivery.

### 9.7 API key call

1. Request hits `/v1/open/*` with a bearer secret.
2. API extracts the prefix, looks up the hash, compares in constant time, checks status/expiry/scope/account.
3. GCRA rate limit in Valkey; over limit 429 with `Retry-After`.
4. Handler runs; the request log row is written asynchronously (or in a batch) with key, status, duration.
5. The response uses the same error envelope; secrets and bodies are never logged.

### 9.8 Webhook delivery

1. A domain event is written to the outbox in the same transaction as the change.
2. The relay reads the outbox, finds enabled endpoints for the event/account, creates deliveries.
3. Worker POSTs the signed body; 2xx marks delivered; other answers retry with 5 s doubling to 120 s, max 3
   attempts; every attempt updates the delivery row.
4. Failure count and last delivery update the endpoint; a broken endpoint is visible in the UI.

### 9.9 Support

1. User creates a ticket with category, body and files → `open`, auto-acknowledgement system message.
2. Operator replies → `awaiting_you`, e-mail notification; user opens the ticket → unread cleared.
3. User replies → `open`; resolving adds a system event; a reply reopens.
4. Rating after resolution; internal notes are never visible to the user.

### 9.10 Analytics projection

1. Domain events are consumed into an idempotent projection keyed by event id.
2. Daily rows are upserted in the business zone.
3. A nightly reconciliation rebuilds the last N days from source and compares counts; a mismatch alerts.
4. Dashboards read only the projection; a cold start can rebuild from source.

## 10. Async work and scheduling

| Job | Queue | Trigger | Idempotency |
|---|---|---|---|
| `catalog.parse_price_list` | `bulk` | upload/replace | `(price_list_id, object_hash)` |
| `catalog.recompute_listings` | `bulk` | import/markup change | per account/product batch |
| `catalog.notify_price_changes` | `default` | import | event id |
| `analytics.project_event` | `bulk` | outbox | event id |
| `analytics.rebuild_day` | `bulk` | nightly | `(account_id, day)` |
| `messaging.deliver_ws` | `default` | message | message id |
| `api_access.deliver_webhook` | `default` | event | delivery id |
| `api_access.retry_webhooks` | `default` | schedule | delivery id |
| `support.notify_reply` | `critical` | reply | message id |
| `billing.charge` | `critical` | renewal | subscription/period |
| `orders.expire_reservations` | `default` | schedule | reservation id |
| `files.cleanup_abandoned_uploads` | `bulk` | schedule | upload id |
| `notes.process_recording` | `meeting` | meeting end | `(session_id, source)` |
| `mail.sync_mailbox` | `default` | schedule / push | cursor |
| `calendar.sync_calendar` | `default` | schedule / push | cursor |
| `accounts.expire_invitations` | `bulk` | schedule | invitation id |
| `identity.export_account` | `bulk` | request | job id |
| `identity.delete_account` | `critical` | deletion due | deletion id |

Retries: `RETRY_TRANSIENT` for infrastructure failures, `NO_RETRY` for money/e-mail unless the provider
supports idempotency. Every task tolerates running twice.

## 11. Capacity and performance

**Design assumptions to validate in G9.** These are planning numbers, not measured facts.

| Quantity | Value | Derivation |
|---|---|---|
| DAU | 10 000 | Gorbusha design point reused as the platform target |
| Supplier accounts | 500 | assumption |
| Store accounts | 3 000 | assumption |
| Supplier users / store users | 2 000 / 8 000 | assumption |
| Catalogue | 500 × 10 000 = 5 M products; 5 M current offers; 2.5 M market listings after best-offer collapse | 10 000 SKU per supplier |
| Price history | 500 × 3 lists/month × 5 000 rows = 7.5 M offers/month; 90 M/year | keep 12 months in partitions, archive older |
| Orders | 2 000/day, peak 10/s; 5 lines average → 10 000 items/day | 3 000 stores × ~5 orders/week |
| Sales | 50 000/day, peak 20/s; 18 M/year | 3 000 stores × ~17/day |
| Messages | 100 000/day, peak 50/s | assumption |
| Open API | 2 M requests/day, peak 200/s | assumption |
| Webhooks | 300 000 deliveries/day, peak 80/s | assumption |
| Price-list files | 500 × 3/month × 200 KB = 300 MB/month | plus attachments/recordings on S3 |
| Concurrent meetings | 50 | Gorbusha is a commerce tool, not a meeting product |
| DB size | catalogue + orders + sales < 1 TB/year/home | indexes included; sales/offers partitioned |
| HTTP latency | p95 300 ms cabinet / 500 ms market | keyset pagination, covering indexes, no N+1 |

**Bottleneck audit.** The known risks are: the market query over 2.5 M listings with deep filters, price-list
parsing bursts, sales ingestion at month-end, webhook fan-out, and analytics rebuilds. Mitigations: keyset
pagination, materialized `market_listings`, partial/trigram indexes, `EXPLAIN` gates in tests, bulk upserts,
partitioned tables, bounded queues, backpressure, and a dedicated analytics role. Measure before optimizing.

## 12. Resilience and degradation

| Failure | Behaviour |
|---|---|
| PostgreSQL home down | 503 `home_unavailable` + `Retry-After` for that home; other home unaffected; catalogue/orders read fails closed; no write is acknowledged |
| Valkey down | Rate limits fail open (counted); locks fail closed where correctness matters; WS presence degrades; task queue pauses with alert; the API keeps serving reads/writes that do not need a lock |
| S3 down | Uploads/downloads 503 `storage_unavailable` for that home; metadata reads continue |
| LiveKit down | Meetings 503 `video_unavailable`; the rest of the product continues |
| AI provider down | Leo shows a coded error; no marketplace flow depends on it |
| Mail/calendar provider down | The mailbox/calendar shows a reconnect/problem state; other features continue |
| Webhook receiver down | Delivery retries with backoff; endpoint marked failing; the event stays in history |
| Telegram down | Bot commands fail with a coded error; API keys and webhooks continue |
| Payment provider down | Checkout 503; existing subscriptions continue; reconciliation retries |
| Analytics projection lag | Dashboards show the last complete day and a "stale" marker; source screens remain correct |
| Queue backlog | Bounded streams; oldest/lowest priority dropped with alert; imports and webhooks resume |

Single points of failure: the compute plane, each home's PostgreSQL primary, Valkey, S3, LiveKit. Mitigations:
standby + PITR, managed Valkey replica, bucket versioning/lifecycle, LiveKit restart policy, two edge nodes.

## 13. Security and privacy

- **Authentication:** password hashing bcrypt; access tokens short-lived; refresh rotation with family
  revocation; CSRF on cookie refresh; session list and revoke.
- **Authorization:** every account read through the account predicate; every write through a permission
  dependency; RLS as the second line; admin actions audited. No client-supplied account id is trusted.
- **API keys:** high-entropy, hashed, prefix lookup, constant-time compare, scopes, expiry, revoke, rate limit;
  secrets shown once; logs never contain the secret or request bodies.
- **Webhooks:** HMAC signing with per-endpoint secret; timestamp to prevent replay; HTTPS only; SSRF guard
  (no private/link-local addresses, DNS re-resolution, redirects disabled).
- **Telegram:** bot token encrypted with Fernet; webhook secret checked; no token in logs.
- **Files:** presigned URLs short-lived, content-type/length pinned; downloads through the edge with
  `X-Content-Type-Options: nosniff` and `Content-Security-Policy: sandbox`; no executable previews.
- **SQL console:** read-only transaction over an allowlist of catalogue tables (the `products` view is
  `security_invoker`), writes/DDL/comments/system schemas, escape strings and every function outside a closed
  list refused ([ADR 0116](../adr/0116-sql-console-closed-function-list.md)), plan checked for foreign
  relations, max rows, 4 MB per answer, statement timeout; row-level security supplies the account predicate.
- **PII:** no personal data in logs/metrics/traces; account ids only; email HMAC outside the home; export and
  deletion registry; retention by table.
- **Cross-border:** AI calls only with the person's consent; the decision and consent are recorded; no
  personal data in the operator's Telegram alerting.
- **Dependencies:** pinned versions, pip-audit, Bandit, Semgrep, no secrets in Git.
- **Rate limits:** sign-in, password reset, registration, API keys, messaging, support, uploads.

## 14. Observability

- **Logs:** structlog JSON, Russian messages, English fields, request/account/user/task ids; no bodies, tokens,
  emails or message text.
- **Metrics:** HTTP duration by route/status/home; DB pool; queue depth and task duration; import duration and
  rows; listing recompute; order transitions; reservation count; messaging delivery latency and sockets; API
  key requests/rate-limit decisions; webhook delivery outcomes; support first response; analytics projection lag;
  mail/calendar sync; billing.
- **Traces:** one server span per request, client spans for DB/HTTP/Redis/S3, no raw paths/queries/PII.
- **SLOs:** sign-in 99.9%; catalogue read p95 300 ms; order write p95 400 ms; message delivery p95 1 s;
  webhook first attempt p95 5 s; import p95 60 s for 50k rows.
- **Alerts:** home unavailable, queue depth > threshold, import failure rate, webhook failure rate, payment
  reconciliation mismatch, API 5xx rate, message delivery lag, analytics stale, certificate expiry.
- **Dashboards:** marketplace funnel, catalogue health, API platform, messaging, support, billing, infrastructure.

## 15. Deployment and technology stack

### 15.1 Deployment

- One image, four roles; Docker Compose on the plane; one managed PostgreSQL in the EU, managed Valkey and one S3 bucket (ADR 0090).
- NGINX edge: TLS, static cabinet, `/v1`, `/v1/ws`, `/app/*`, `/store/*`, `/admin/*`, LiveKit/TURN names.
- CI builds the image from a green commit, runs migrations in a controlled step, deploys staging, then plane.
- Rolling deploy with `server.shutdown` for WS; migrations expand-only, backward compatible.
- Backups: PITR of the EU cluster, S3 versioning/lifecycle, restore rehearsal.

### 15.2 Stack

| Area | Technology | Purpose |
|---|---|---|
| Backend | Python 3.14, FastAPI, Pydantic v2, pydantic-settings | API, schemas, config |
| Data | SQLAlchemy 2 async, psycopg 3, Alembic | ORM, migrations |
| PostgreSQL | latest supported, PgBouncer | Source of truth |
| Valkey | managed Redis-compatible | Tasks, locks, rate limits, WS, presence |
| Redis | cache | LRU only |
| S3 | aiobotocore | Files, exports, recordings |
| Async | TaskIQ on Valkey Streams | Workers, scheduler |
| Import | `python-calamine` for xlsx/xls (verify on Python 3.14; fall back to `openpyxl` + `xlrd`), `csv` (stdlib) | Price-list parsing |
| Files | Pillow, pypdf, python-docx, python-pptx, striprtf | Previews/text extraction if needed |
| HTTP | HTTPX | Telegram, webhooks, providers |
| Mail | aiosmtplib, IMAP client | Mail |
| AI | OpenRouter, Google Gemini/OpenAI as configured | Leo |
| Meetings | LiveKit | Video rooms |
| Observability | structlog, OpenTelemetry, Prometheus, Loki, Tempo, Grafana | Logs, metrics, traces |
| Testing | pytest, pytest-asyncio, Hypothesis, testcontainers/local Compose | Unit/integration/property |
| Quality | Ruff, mypy strict, import-linter, python-doctor, Bandit, Semgrep, pip-audit | Gates |
| Frontend | React 19, TypeScript, Vite, TanStack Query, Zustand, use-intl | Cabinet |
| Contracts | OpenAPI 3.x, generated TypeScript client | Backend ↔ frontend |

**Not in the target stack:** Qdrant, Nango, Jev/decision layer, desktop capture SDKs, MCP server,
public site.

## 16. Invariants

| id | Invariant |
|---|---|
| inv-1 | A person has one home; an account has one home; a person joins only accounts of their home at launch |
| inv-2 | Every account resource is read through the account predicate and written only with the required permission |
| inv-3 | An API key belongs to exactly one account; its scopes never exceed the role's allowed set; its secret exists only as a hash |
| inv-4 | A purchase order has exactly one store and one supplier; a draft may have many suppliers; a split is atomic |
| inv-5 | The store cannot set a unit price other than the current listing; a changed price is rejected |
| inv-6 | Every sent order line has an active reservation until released or consumed; stock is never oversold by the platform |
| inv-7 | The order state graph is enforced; every transition is a conditional update and writes one event |
| inv-8 | A supplier's purchase prices and markup are never exposed to a store; the market exposes sale prices only |
| inv-9 | A product key is unique per account; the same offer is not imported twice; a re-import replaces a list atomically |
| inv-10 | Markup resolution follows the fixed precedence; a sale price is never negative |
| inv-11 | A message has a gapless `seq` per conversation; a retried send creates one message |
| inv-12 | A conversation is visible only to its two accounts (or the support participants); blocked accounts cannot send |
| inv-13 | A webhook delivery is signed; a repeated delivery id is not signed twice for the same attempt; failures are retried with backoff |
| inv-14 | A payment is acknowledged only after its row commits; one charge per order/renewal |
| inv-15 | Analytics is derived and rebuildable; a dashboard never changes source data |
| inv-16 | A deleted account loses keys, webhooks, bots and grants; its data is erased through the registry |
| inv-17 | Every admin action and account access change writes an audit event in the same transaction |
| inv-18 | No secret, token, password, e-mail body, message text or file content appears in logs, metrics or traces |
| inv-19 | A migration is expand-only until the new code is live; every revision has a working downgrade |
| inv-20 | A slice imports another slice only through its `contracts`; the domain imports no framework or driver |

## 17. Open items

The full register is [06-DECISIONS.md](06-DECISIONS.md). The blockers before implementation:

1. **GB-D1** package rebrand `shosai` → `gorbusha`.
2. **GB-D2** accounts/tenancy and the removal of workspaces.
3. **GB-D3** catalogue/sale-price model and the store market.
4. **GB-D4** order lifecycle, price authority, reservations, cancellation rights.
5. **GB-D5** sales ingestion and scopes.
6. **GB-D6** API access scopes, key management permission, webhook headers.
7. **GB-D7** retained collaboration scope and the notes route.
8. **GB-D8** plan catalogue and entitlements.
9. **GB-D9** account onboarding and moderation.
10. **GB-D10** dashboard dimensions, automation source, notifications.
11. **GB-D11** mail providers, messenger links, external integrations.
12. **GB-D12** data homes for Gorbusha.
