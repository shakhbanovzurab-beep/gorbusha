# Gorbusha ↔ Gorbusha reconciliation

- **Status:** analysis. Verdicts are **Reuse**, **Adapt**, **Exclude** or **New**.
- **Basis:** [01-FUNCTIONAL_MAP.md](01-FUNCTIONAL_MAP.md); the Gorbusha backend slices listed in
  `backend/src/shosai/composition/features.py`; the Gorbusha design in `docs/design/ARCHITECTURE.md` and
  `docs/design/leo/ARCHITECTURE.md`; the plan of record in `docs/plan/SLICE_MAP.md`.
- **Rule:** reuse infrastructure, not product behaviour. A Gorbusha feature is kept only if a routed Gorbusha
  screen or a confirmed user scenario needs it.

## 1. Summary

| Verdict | Gorbusha slices | Gorbusha target |
|---|---|---|
| **Reuse** | `identity` (auth/session/profile/export/deletion), `core/*`, `files`, `notes` (recordings), `tasks`, `meetings`, `connectors` (as infrastructure), `agent` (Leo core), `alerting`, `studio` (models only), `billing` (payments engine) | Same slices, account-scoped where needed, with Gorbusha tool/route surfaces |
| **Adapt** | `workspaces` → `accounts`; `billing` plans/entitlements; `tasks` boards; `files` quotas; `meetings` base paths/room scope; `notes` route; `agent` context/tools; `studio` prompts; `admin-users`; `admin-dashboard`; `upgrade` | Renamed/reshaped slices, one tenancy model, Gorbusha plan catalogue |
| **Exclude** | Workspaces UI/projects/teams/shares; hubs; commitments; knowledge; proactive; errands; mcp; chats; releases/download; telemetry; memory UI; platform-prompts admin; desktop capture/voice; public site; leads | Not built for Gorbusha; code deleted or left untouched outside the target |
| **New** | — | `accounts`, `catalog`, `orders`, `sales`, `messaging`, `api_access`, `analytics`, `calendar`, `mail`, `support` |

## 2. Existing backend code: keep, adapt or remove

| Slice / module | Verdict | What happens |
|---|---|---|
| `core/config`, `core/db`, `core/kv`, `core/cache`, `core/storage`, `core/events`, `core/tasks`, `core/idempotency`, `core/pagination`, `core/kernel`, `core/web`, `core/observability`, `core/email`, `core/crypto`, `core/i18n`, `core/documents`, `core/exchange_rates`, `core/schedule`, `core/ports`, `core/access`, `core/account_data`, `core/agent_tools` | **Reuse** | No product semantics; the account model plugs into `core/access` and `core/account_data`. |
| `identity` | **Reuse + small adapt** | Auth, sessions, refresh, password, social, desktop (native clients are out of Gorbusha scope but the routes are harmless), profile, consents, export/deletion, operator sessions. Add `account_kind`/company fields to the admin view and `/v1/access/role`; keep `/v1/me` as the person profile. |
| `workspaces` | **Adapt → `accounts`** | Keep the access policy, membership tables, RLS and audit. Remove project/team/share/domain-join semantics. Add account kind (`supplier|store`), company profile, account status, job titles, permissions, e-mail invitations, account plan. `org_id` becomes the account id; `resource_grants` and access levels are not used (every account resource is organization-level; route permissions decide writes). |
| `billing` | **Adapt** | Keep payments, transactions, auto-charge, invoices, refunds, promo codes, entitlements, checkout. Replace the plan catalogue and entitlements with Gorbusha plans; remove meeting-minutes/knowledge-base/frontier-token semantics that no screen enforces. Keep meeting minutes and file storage because meetings/files remain. Add store plan mapping and admin finance read model. |
| `files` | **Reuse + adapt scope** | Presigned uploads, multipart, folders, storage quota, previews, held objects. Account scope instead of personal/workspace; drop workspace sharing and knowledge-base quota; keep "use with Leo". |
| `notes` | **Reuse + adapt routing** | Recorded sessions, transcripts, write-ups, findings, share links, native-compatible routes. Gorbusha has no routed notes library; keep the slice for meeting recordings and restore the `/app/notes/:id` route or remove the link (GB-D7). |
| `tasks` | **Reuse + adapt** | One task store, boards, columns, cards, subtasks, comments, attachments, stickers, stopwatch. Boards become account-scoped shared boards; drop workspace tasks/projects/Jira unless Jira is confirmed (the kanban still has a Jira dialog; keep the Jira link behind a connector if used). |
| `meetings` | **Reuse + adapt** | LiveKit rooms, calls, passes, chat, reactions, hands, recording, board, broadcasts. Account scope and `/store/meet` paths. Keep the frontend's broadcasts/whiteboard because the screens exist. |
| `connectors` | **Reuse as infrastructure** | OAuth core, grants, token encryption, refresh, revocation, health, provider ports. Gorbusha's active UI no longer shows Settings › Connectors; expose only providers with a consumer (mail/calendar/Jira if used). No Nango. |
| `agent` | **Reuse + adapt** | Threads, runs, actions, streaming, tool registry, approval gateway, skills. Account context and Gorbusha tools for catalog/orders/messaging/accounts; remove hub/workspace tools; keep admin Leo read-only over platform aggregates. |
| `studio` | **Partial reuse** | Keep model catalogue, defaults, role assignments, AI models admin. Platform prompts admin page is not routed; keep prompt storage as internal infrastructure but do not build the admin screen. User Studio page is not routed; Settings › Leo still needs model settings. |
| `memory` | **Exclude from product surface** | No Settings › Memory and no memory route. Leo's thread context is enough. Do not expose or build memory facts; if the agent code requires a port, bind a no-op or remove the dependency. |
| `decisions` | **Exclude from product surface** | No Gorbusha screen or policy consumer. If Leo's agent core imports it, keep only the internal port with a deterministic fallback; do not build/train/operate Jev for Gorbusha. |
| `capture` | **Exclude** | Desktop live capture, voice translation, native hotkeys and live answers have no consumer in the Gorbusha web client. Room track ingest for notes stays with `meetings`/`notes`. |
| `alerting` | **Reuse** | Business events to the operator's Telegram through Alertmanager; no personal data. |
| `studio` platform prompts, `admin-platform-prompts` | **Exclude UI** | No route; do not build the admin screen. |
| `admin-livekit`, `admin-ai-models` | **Reuse** | Screens are routed and use `/v1/admin/*`; keep them. |
| `admin-dashboard` (old analytics/CRM) | **Replace** | The Gorbusha admin dashboard is the ecosystem report; delete the old analytics/CRM demo code. |
| `admin-users` | **Adapt** | The screen lists suppliers and stores with company/city/kind; the backend list becomes account-aware. Add `account_kind`, company, city, account detail; decide person- vs account-level blocking (GB-D9). |
| `admin-billing` | **Adapt/New read model** | Existing billing payments engine; the admin finance overview/transactions/refund/invoice routes are new (`/v1/admin/billing/*`). |
| `admin-support` | **New** | The frontend uses `/api/admin/support/*` mocks; build one `support` slice with user and operator views. |
| `admin-errors`, `admin-apps`, `admin-profile`, `admin-workspaces`, `admin-plans` page | **Exclude** | No routes; delete the frontend slices. |
| `workspaces` frontend, `hubs`, `knowledge-base`, `productivity`, `download`, `chats` screens, `workspace` | **Exclude** | No routes; delete or quarantine. |
| `notes`/`studio`/`productivity` orphan pages | **Exclude except notes** | Notes is consumed by meetings; the rest are not. |

## 3. Slice-by-slice

### 3.1 `identity` — Reuse

**Kept:** sign-in by password, refresh cookie, access token in memory, logout, social sign-in, desktop code
exchange (harmless), e-mail verification, password reset, profile, avatar, time zone, language, devices,
sessions, export, deletion, consents, operator session, admin users base, home routing, directory.

**Adapted:**
- `/v1/access/role` returns `{role, roles, home}` for the signed-in person. `roles` is derived from active
  account memberships (`supplier`, `store`) plus the operator flag (`admin`). The first role is the person's
  primary portal, used for `home` and the sidebar.
- `AdminUser` gains `account_kind`, `company`, `company_id`, `city`, `account_detail` (optional for backward
  compatibility).
- Account blocking vs person blocking is a decision (GB-D9). Recommended: account block freezes the account's
  members; the person keeps their other account. The admin screen must show accounts, not only people.

**Not carried:** registration self-service is disabled in the UI; the endpoints may remain but are not a
Gorbusha product surface until onboarding is decided.

### 3.2 `workspaces` → `accounts` — Adapt

**Kept infrastructure:** the access policy shape (`readable`, `manageable`, `filter_readable`), membership
tables, RLS helpers, audit, invitations, seat/plan hooks, account data registry.

**Removed:** workspaces as a separate collaboration space; projects; teams; per-resource grants and access
levels; domain joins; workspace knowledge; share records; workspace settings; workspace billing seats.

**Added:** account kind and status; supplier/store profile; job titles and permissions; account plan; team
invitations; account-level API access; account-level analytics.

**Data migration:** `organizations` → `accounts`; `memberships` keep `(account_id, user_id)`; `org_id` columns
become `account_id` (or stay `org_id` with an explicit comment in G0 to avoid a risky rename; the API and docs
use `account_id`). The access level is always `organization`; `resource_grants` is dropped. The recommended
implementation is a real rename in one migration, because the codebase is still small enough and the naming
clarity is worth it.

**Tenancy rule:** a person can be a member of several accounts of their data home. A request names the active
account by the portal role (`supplier`/`store`) and, when a person has several accounts of one kind, by an
`X-Account-ID` header (future switcher). At launch the primary account of the role is used.

### 3.3 `catalog` — New

No Gorbusha slice owns this. Build from the frontend:
- upstream vendors, price lists, import runs, parser strategies for `price|preorder|stock`;
- canonical products and offers; category classifier; price history;
- markup rules/overrides; sale price calculation; market listings;
- saved views; restricted SQL; exports; automation settings/runs.

Reuses: `files` for uploads/objects, `core/tasks` for parse jobs, `core/events` for `catalog.*`,
`core/idempotency`, `core/pagination`, `billing` for storage/plan limits, `accounts` for supplier ownership,
`analytics` for freshness/margin projections.

### 3.4 `orders` — New

No Gorbusha slice owns marketplace purchase orders.
- one canonical order store, draft and split, order events, reservations, number sequence;
- supplier and store projections with different labels and allowed transitions;
- open API order creation/status and webhooks;
- links to messaging (write to supplier) and analytics.

Reuses: `core/idempotency` for open API create, `core/events` for `order.*`, `accounts`, `catalog`, `files`
(no bytes, but attachments later), `billing` (no order payment in the UI).

### 3.5 `sales` — New

No Gorbusha slice owns the store's consumer sales.
- sale + items, channels, statuses, cost/margin, bot username, manager;
- ingestion through the open API and Telegram bot; idempotency by external id;
- read model for the sales screen and store dashboard.

### 3.6 `messaging` — New

Gorbusha has `chats` (team chats via Telegram/Slack), which is a different product. Gorbusha needs 1:1
account conversations and support chat.
- conversations, messages, attachments, reactions, pins, blocks, read state, presence, WebSocket;
- one slice for supplier and store panels; support conversations link to `support`;
- message attachments use `files`; user blocking is account-level.

**Not carried:** Gorbusha `chats` (workspace team chats, Slack/Telegram ingestion, Leo digests), `mcp`,
`proactive` delivery.

### 3.7 `api_access` — New

Gorbusha has no external API key product. Build:
- keys, hashes, prefixes, scopes, rate limits, expiry, revoke/delete;
- request logs, webhooks and deliveries, Telegram bot, playground;
- open API handlers and per-account scope enforcement;
- reuses `core/idempotency`, `core/kv` (GCRA), `core/events` (outbox), `core/tasks` (delivery), `core/crypto`
  (token encryption), `catalog`/`orders`/`sales` read/write ports, `accounts` for account resolution.

### 3.8 `analytics` — New read model

Gorbusha's composition rule says a screen calls its owners. The Gorbusha dashboards need cross-slice
aggregates that would otherwise be request waterfalls or unbounded scans. Build a read-model slice:
- daily account metrics (orders, revenue, purchases, average order, margin, catalogue freshness, out-of-stock);
- ecosystem metrics (stores/suppliers, both order perspectives, catalogue, attention);
- order funnel and top lists;
- projections updated by outbox events and a daily reconciliation job.

No source data is owned here. Every number is rebuildable from `orders`, `catalog`, `accounts`, `sales`.
The slice exposes one endpoint per dashboard; it does not become a general query API.

### 3.9 `calendar` — New

Gorbusha planned `calendar` but did not build it. Gorbusha routes the calendar in both panels. Build:
- account calendars and events, recurrence, attendees, conference links, focus blocks;
- meeting links for `meetings`;
- optional external sync over `connectors` (Google/Microsoft/CalDAV) only if a provider is configured; the
  Gorbusha settings do not expose connectors, so local calendars are the baseline.

### 3.10 `mail` — New (Gorbusha planned, not built)

Gorbusha's `mail` was fetch-through over connectors. Gorbusha routes a mailbox in both panels.
- mailbox accounts, folders, messages, threads, labels, flags, attachments, drafts, reply/send;
- provider access through `connectors` (Gmail, Outlook, Yandex/Mail.ru over IMAP/SMTP) or a platform mailbox;
- Leo insights (triage, summary, next step, reply-by, draft) are an optional additive layer.

**Open:** provider scope and whether Gorbusha owns a mailbox or only connects the account's existing one
(GB-D11). The UI has no connect flow, so this must be decided before implementation.

### 3.11 `support` — New (Gorbusha planned, not built)

- one ticket store; user view (tickets/thread/attachments/rating) and operator view (conversations, status,
  assignee, priority, internal notes, canned replies);
- e-mail notification on reply; live update as additive;
- reuses `files` for attachments and `identity` for operators.

### 3.12 `billing` — Adapt

**Kept:** plans, prices, subscriptions, payments, refunds, invoices, promo codes, entitlements, checkout,
sales inquiry, payment webhooks, reconciliation, admin plans.

**Changed:** plan catalogue and entitlements for Gorbusha. The store's `Старт|Рост|Бизнес|Про` and the
upgrade page's Individual/Team/Enterprise must become one catalogue. The minimum entitlement set is:
`file_manager_gb`, `meeting_minutes_per_month`, `room_participants`, `team_members`, `api_access`,
`price_lists`, `catalog_products`, `support_priority`. Only the limits a screen/gate enforces are mandatory;
the rest may be informational. Remove knowledge-base and frontier-token limits unless Leo billing needs them.

**New:** `/v1/settings/billing` (plan, renewal, payment methods, invoices) and admin finance endpoints
(`/v1/admin/billing/overview`, `/transactions`, `/refund`, `/invoice`).

### 3.13 `agent` (Leo) — Reuse + adapt

**Kept:** threads, runs, SSE v2, Action Gateway, approvals, tool registry, skills, streaming, admin Leo.
**Adapted:** Gorbusha tools:
- `catalog`: search products/offers, explain a price, apply markup (write, approval), list price lists.
- `orders`: list/read orders, change status (write, approval), create a draft from a request (write).
- `messaging`: draft/send a reply (write, approval), summarize a conversation (read).
- `accounts`: read team, read account profile.
- `analytics`: read dashboard numbers.
- `files`, `tasks`, `meetings`, `notes`, `mail`, `support`: retained with account scope.
**Removed:** workspace/hub/commitments/knowledge tools, chat digests, memory tools, proactive/errands.
**Context:** the Leos panel is visible in both panels and admin; it must know the active account and portal
role.

### 3.14 `studio` — Partial reuse

**Kept:** model catalogue, defaults, role assignments, AI models admin, Settings › Leo model selection.
**Removed:** the Studio page, platform-prompts admin screen, user prompts/context UI, prompt skills. Prompt
storage may remain internal if the agent needs it; no admin surface.

### 3.15 `files`, `tasks`, `meetings`, `notes` — Reuse with account scope

- **files:** account-scoped folders/files; storage quota from billing; "use with Leo"; presigned uploads.
  Drop workspace sharing and knowledge quota.
- **tasks:** account-scoped boards and cards; one task store; keep subtasks/comments/attachments/stickers/
  stopwatch. Drop workspace tasks/projects and (unless confirmed) Jira. The frontend still has a Jira dialog;
  keep the Jira connector path behind a feature flag if the owner wants it.
- **meetings:** account-scoped rooms; keep chat, reactions, hands, recording, board, broadcasts. Drop the
  native/client-specific paths that no Gorbusha client calls; keep the web routes.
- **notes:** recordings for the supplier's meetings; restore the route or remove the link. No notes library
  screen in Gorbusha, so the backend may expose only what the meetings screen and the meeting page need.

### 3.16 Excluded Gorbusha slices and why

| Slice | Reason |
|---|---|
| `workspaces` product surface (workspaces, projects, teams, shares, workspace members/seats) | Gorbusha accounts are companies, not collaboration workspaces; no screens. |
| `hubs`, `commitments` | No routes; the hub chip is a leftover import. |
| `knowledge` | `knowledge-base` page is not routed; file manager's knowledge quota is a leftover. |
| `proactive`, `errands` | No Today feed/reminders screen. |
| `mcp` | No Settings › MCP section in the active settings list. |
| `chats` | No chat screens; only the Account › Messengers link UI remains, and it is open (GB-D11). |
| `releases`, `download` | No `/app/download` route. |
| `telemetry` (client errors, product analytics) | No admin Errors page; the admin dashboard is ecosystem-only. |
| `memory` UI, `decisions` product surface | No screens; exclude unless the agent core requires an internal port. |
| `capture` (desktop live capture, voice translation, hotkeys) | No desktop clients in Gorbusha; the web client uses LiveKit rooms instead. |
| `site` (public site, SEO) | No `site/` in the repository; no public pages. |
| `leads` | No registration/consent flow for it. |
| `studio` user screens, platform prompts admin | No routes. |
| `admin-errors`, `admin-apps`, `admin-profile`, `admin-workspaces`, `admin-plans` page, `admin-platform-prompts` | No routes. |

## 4. Capability-level mapping

| Gorbusha capability | Gorbusha capability | Verdict | Note |
|---|---|---|---|
| Email/password sign-in, sessions, profile | identity | Reuse | Add portal roles. |
| Multi-role person (supplier+store) | one person + workspaces | Adapt | Memberships in accounts, not workspaces. |
| Team and job permissions | workspace roles/members | Adapt | Job titles replace roles; no teams. |
| Price list import | none | New | Parser strategies. |
| Catalogue and offers | none | New | Canonical products, offers, categories. |
| Markup and sale price | none | New | Precedence rules. |
| Store market | none | New | Sale-price listings. |
| Purchase draft and orders | none | New | One order store. |
| Supplier order queue | none | New | Projection of the same orders. |
| Store sales | none | New | Ingestion. |
| Supplier/store messenger | chats (different) | New | 1:1 account messaging. |
| API keys, open API, webhooks, Telegram | none | New | External contract. |
| Dashboards | productivity/admin analytics (demo) | New read model | Cross-slice aggregates. |
| Video meetings | meetings | Reuse | Account scope. |
| Meeting recordings/notes | notes | Reuse | Restore route. |
| Calendar | planned, not built | New | Account calendars. |
| Mail | planned, not built | New | Provider decision. |
| Kanban | tasks | Reuse/adapt | Shared boards. |
| Files | files | Reuse/adapt | Account scope. |
| Support | planned, not built | New | One ticket store. |
| Plans/checkout/invoices | billing | Adapt | Gorbusha catalogue. |
| Leo | agent/studio | Reuse/adapt | Account tools. |
| Admin ecosystem dashboard | admin analytics/CRM demo | Replace | Real aggregates. |
| Admin users | identity admin users | Adapt | Account kind/company. |
| Admin billing | billing + mocks | Adapt/New | Finance read model. |
| Admin AI models/LiveKit | studio/meetings | Reuse | Existing API. |
| Admin support | planned, not built | New | Operator view. |

## 5. Infrastructure kept from Gorbusha

These are not product features and must not be removed while removing Gorbusha capabilities:

- **Process model:** one modular monolith, one image, `api`/`ws`/`workers`/`scheduler` roles.
- **Code layout:** `core/`, `features/<slice>/`, `composition/`, `entrypoints/`; `module.py` per slice;
  `contracts/` as the only cross-slice import; import-linter contracts (`layers`, `features meet through
  contracts`, pure kernel/domain).
- **Configuration:** `pydantic-settings`, environment only, production gate, documented variables.
- **Data access:** home-aware pools, short transactions, `TenancyScope`, RLS helpers, PgBouncer/psycopg,
  migrations with `applies_to` and working downgrades, monthly partitions, schema tests.
- **Reliability:** outbox + `processed_events`, TaskIQ on Valkey Streams, idempotency/effect keys, cursor
  pagination, one error envelope, rate limits (GCRA), locks with outage policy, circuit breakers, retries.
- **Storage:** S3 per home, presigned uploads, key layout, lifecycle, held objects.
- **Observability:** structlog, OpenTelemetry, Prometheus metrics, Grafana stack, alerting, SLOs, debug
  switches, telemetry drop counters.
- **Security:** token hashing, refresh cookie/CSRF, Fernet key ring, no secrets in logs, production checks,
  Bandit/Semgrep/pip-audit.
- **Testing:** test databases claimed by advisory lock, integration tests, model-facing English test, route
  snapshots, architecture tests, property-based tests (Hypothesis), load tests.
- **Delivery:** Docker Compose, NGINX edge, CI/CD, staging, one image, release script.

## 6. What must not be copied

- The Gorbusha feature set "because it exists": knowledge, hubs, proactive, team chats, memory UI, studio,
  releases, telemetry, public site.
- The workspace/access-level model as a product model. Keep the policy infrastructure, use account-level
  access.
- The Gorbusha plan catalogue and entitlements.
- The Gorbusha admin analytics/CRM demo data.
- The Gorbusha demo/mock contracts as if they were production contracts. The frontend mocks are samples; the
  target contracts are designed in [04-API_CONTRACTS.md](04-API_CONTRACTS.md).
- Gorbusha naming where it confuses Gorbusha (`workspace`, `org_id`, `meeting` for a recording). Rename in the
  target model and document the mapping.
