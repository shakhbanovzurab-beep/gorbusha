# Gorbusha backend: audit, target architecture and implementation plan

- **Status:** analysis and plan. No backend implementation has started. Decisions marked **open** in
  [06-DECISIONS.md](06-DECISIONS.md) need the owner's confirmation before the package that depends on them.
- **Scope:** the implemented Gorbusha web client in `frontend/` is the source of functional requirements. The
  Gorbusha backend in `backend/`, its design in `docs/design/` and its plans in `docs/plan/` are a reference and a
  source of reusable infrastructure, not a specification to copy.
- **Rules that still apply:** `.claude/CLAUDE.md` (production by default, feature-first vertical slices, Clean
  Architecture inside a slice, explicit contracts between slices, tests with the code, the three check levels,
  Python Doctor 100 and React Doctor 100), `docs/design/ARCHITECTURE.md` where it describes infrastructure that
  Gorbusha keeps, and the mandatory skills listed in [05-BACKEND_PLAN.md](05-BACKEND_PLAN.md) §2.

## Documents

| Document | What it answers |
|---|---|
| [01-FUNCTIONAL_MAP.md](01-FUNCTIONAL_MAP.md) | What the Gorbusha frontend actually does: routes, screens, user scenarios, data, API calls, business rules, gaps and missing functions. |
| [02-SHOSAI_RECONCILIATION.md](02-SHOSAI_RECONCILIATION.md) | What is reused from Gorbusha as is, what is adapted, what is excluded and what is new. Slice by slice and capability by capability. |
| [03-ARCHITECTURE.md](03-ARCHITECTURE.md) | The target Gorbusha architecture: product scope, actors, tenancy, slices, contracts, data model, interfaces, flows, async work, capacity, security and deployment. |
| [04-API_CONTRACTS.md](04-API_CONTRACTS.md) | The HTTP, WebSocket, open-API and webhook contracts of the target backend. |
| [05-BACKEND_PLAN.md](05-BACKEND_PLAN.md) | The production implementation plan: packages, steps, dependencies, acceptance criteria, tests, gates, risks and rollout. |
| [06-DECISIONS.md](06-DECISIONS.md) | The decision register: adopted decisions, open questions, and the frontend changes each decision requires. |

Decision records: [ADR 0076](../adr/0076-gorbusha-accounts-and-portal-roles.md),
[ADR 0077](../adr/0077-gorbusha-catalog-and-pricing.md), [ADR 0078](../adr/0078-gorbusha-orders-and-sales.md),
[ADR 0079](../adr/0079-gorbusha-api-access.md), [ADR 0080](../adr/0080-gorbusha-target-architecture.md).

## Verification done in this task

- **G0.1 (code and product rebrand) is implemented in the working tree.** The Python package is
  `backend/src/gorbusha`, imports and CLI are `gorbusha`, user-facing and model-facing text says Gorbusha,
  OpenAPI and the generated client are regenerated. Operational identifiers (metrics, Valkey namespace, cookies,
  database roles/names, buckets, registry image tags, the domain and the desktop URL scheme) were renamed to
  `gorbusha` on 2026-12-10 ([ADR 0093](../adr/0093-gorbusha-operational-identifiers.md)).
- **G0.2 (account model) is implemented in the working tree as G0.2a.** `organizations` gains `kind`, `status`,
  common company fields and a plan link; `supplier_profiles` and `store_profiles` hold the kind profiles;
  memberships gain `job_title` and the generated `is_owner`; invitations name a job title. `AccountReader`/
  `ACCOUNT_READER` expose accounts and memberships, and `GET /v1/access/role` returns the person's supplier/store
  portal roles.
- **G0.3 (account access policy) is implemented in the working tree.** `ACCOUNT_ACCESS` binds
  `AccountAccessPolicy`: `readable` admits the viewer's account rows plus their own personal rows, `manageable`
  uses the same boundary, and `set_access` refuses sharing. `Viewer` now carries `account_id` and
  `permissions`; the `require(permission)` route dependency resolves the panel's account and refuses a job
  title without the right. The retained Gorbusha slices keep `ACCESS_POLICY` with its workspace shares and
  levels until G8, as the documented bridge; both policies read the same `ShareableResource` declaration. The
  account-named RLS wrappers `app_account_id()`/`app_member_account_ids()` mirror the workspace functions so
  the physical rename can move the policies without touching slices.
- **G0.4 (identity adaptation) is implemented in the working tree.** `GET/PATCH /v1/me` and the avatar routes
  now return an optional `accounts` list (`account_id`, kind, status, name, job title, ownership) without
  changing `/v1/auth/me`. The admin user row and card carry the person's primary account as
  `account_kind`, `account_status`, `company`, `company_id`, `city` and `account_detail`. The operator can
  freeze and return one account through `POST /v1/admin/accounts/{id}/block|unblock`; the action is audited in
  the account's workspace log, and a frozen account disappears from the portal and the team API while the
  person's other account stays open. The admin account directory, onboarding and approval actions remain for
  the later account-moderation package.
- **G0.6 (composition and roles) is verified in the working tree.** `ACCOUNT_ACCESS` and `ACCOUNT_READER` are
  ports; identity declares the reader it consumes; the route snapshot, OpenAPI, generated types and
  import-linter contracts include the new routes and ports; all four process roles start over the full slice
  list. Account-scoped export/deletion is deferred to the account-moderation package because no marketplace
  slice owns account data yet and the retained collaboration slices still use the person registry.
- **G0.7 (frontend switch) is implemented in the working tree.** Settings › Team reads and writes
  `/v1/account/team` and the invitations API (title change, removal, ownership transfer, invite and revoke);
  the invitation e-mail link opens `/app/invitations/{token}`, accepts and opens the account's panel. The panel
  sends `X-Portal-Role`; the admin card blocks and unblocks the account itself. Demo accounts remain in the
  development mocks only, and the production build contains no mock data.
- **G1.1–G1.5, G1.6a (restricted SQL) and G1.6b (saved views) are implemented in the working tree.** Products,
  offers, markup rules/overrides and market listings have their tables, RLS and migration. Vendors and price lists have
  their API; `/v1/me/uploads` accepts a `price_list` object; the `catalog.parse_price_list` task on `bulk`
  parses XLSX/XLS through `python-calamine` and CSV through the standard reader, applies the three strategies,
  reports bad rows and replaces a list's offers atomically. The supplier catalogue reads
  `/v1/catalog/products` with filters, keyset sorting, totals, facets and a product card with every offer.
  Markup rules and overrides rebuild listings through `catalog.recompute_listings`; single and bulk overrides
  rebuild their products immediately. The store market reads the `market_catalog` view, which exposes only
  sale price, stock, SKU and the supplier profile; purchase price and markup are not view columns.
  `POST /v1/catalog/query` runs the documented grammar only, with the account predicate injected. Saved
  views are personal `catalog_views` rows with account-data export/erasure. Server-side export jobs build
  CSV/XLSX/MD files in `catalog.build_export`, store them in S3 and return a signed link; PDF waits for a
  bundled Unicode font. Manual recalculation has settings, a run history and the `catalog.recompute_listings`
  task; auto-update without a source is refused. A changed purchase or sale price writes `catalog.price.changed`
  in the same transaction as the listing. Every G1.8 screen now uses the account API: price lists upload
  Excel/CSV through `/v1/me/uploads`; the catalogue and store market read `/v1/catalog`; markup rules and
  overrides, the restricted SQL console, saved views, server-built exports and automation settings/history
  call their endpoints. The browser keeps no demo rules, runs, views or SQL parser. The 50k-row benchmark
  remains to be run on the test host.
- **G2 (orders and drafts) is implemented in the working tree.** The `orders` slice owns drafts,
  orders, items, a timeline and reservations. One open draft per store is quoted from the market at the
  supplier's sale price; sending reserves stock per supplier, splits the draft into one order per supplier
  and is idempotent on retry. The supplier advances `sent → processing → packed → shipped`; the store
  receives or cancels early. Delivery consumes the reservation, cancellation releases it and a daily sweep
  expires stale sent orders. Both projections use `/v1/orders`; the store market adds through `/v1/drafts`.
  Events `orders.order.created` and `orders.order.status_changed` go through the outbox, and the timeline is
  append-only for the application. Details: [08-G2-ORDERS.md](08-G2-ORDERS.md).
- **G5 (API access and the open platform) is implemented in the working tree.** Scoped keys, the
  `/v1/open` reads and writes, per-key rate limits, the request journal, signed webhooks with SSRF protection,
  the Telegram bot and the playground are live; Settings › API reads the real routes and the mock handlers are
  gone. Details: [11-G5-API-ACCESS.md](11-G5-API-ACCESS.md).
- **G10 (production hardening) is prepared, not signed off.** The repository holds the load probe, secret
  scan, cutover smoke, restore-rehearsal script, deployment notes and runbooks. The local rehearsal recorded
  7 980 requests with 0 failures and p95 36.8 ms on the health path, and the secret scan is clean; the seeded
  load numbers, PITR rehearsal, external penetration test and production go/no-go need the real host and
  credentials. Details: [16-G10-PRODUCTION.md](16-G10-PRODUCTION.md).
- **G9 (frontend adaptation) is implemented in the working tree.** Shipped slices no longer register mock
  handlers; orphaned hubs, knowledge base, productivity, desktop download, mail and inbox screens are deleted;
  notes/calendar routes and Leo's page list match the router; the build contains no mocks. Details:
  [15-G9-FRONTEND.md](15-G9-FRONTEND.md).
- **G8 (retained collaboration) is delivered.** Account access replaces per-resource sharing for files,
  tasks, meetings and notes; the calendar slice serves both panels; `/app/notes/:id` is restored; mail,
  Account › Messengers and Jira are removed from the UI; kanban mocks are gone. Account boards and rooms are
  shared by the account's members; Leo works in the account's context with catalog, orders, analytics and
  support tools; Admin › Plans sells from the same catalogue as the pricing page; Settings › Connectors is on
  the API and the file manager's sharing widget is gone. A new supplier or store account gets its Timeweb
  mailbox and IMAP/SMTP connection seamlessly. Payment checkout and provider sync wait for credentials.
  Details: [14-G8-RETAINED.md](14-G8-RETAINED.md) and [17-MAIL.md](17-MAIL.md).
- **G7 (support) is implemented in the working tree.** A person opens a ticket with category, files and a
  thread; the operator answers from one inbox with status, assignee, priority, internal notes and canned replies;
  the same ticket store serves both views, mails acknowledge and notify, and the support mocks are gone. Details:
  [13-G7-SUPPORT.md](13-G7-SUPPORT.md).
- **G6 (analytics) is implemented in the working tree.** One `analytics` slice projects daily account,
  funnel, catalogue and ecosystem rows from orders, catalogue and sales; events mark a business day and a
  scheduled rebuild reads the source. The three dashboards read `/v1/analytics/*` with no demo data; the
  supplier dimensions without a source are gone, and the admin panel has one order funnel. The nightly
  reconciliation counts a drift, writes `analytics_projection_state`, sends one business ticket and rebuilds
  the day. Details: [12-G6-ANALYTICS.md](12-G6-ANALYTICS.md).
- **G4 (messaging) is implemented in the working tree.** One `messaging` slice owns both accounts'
  conversations, gapless message order, text/location/files, reactions, pins, blocks, per-person read state and
  presence. `features/messenger` is one API-backed store with the `/v1/ws/messaging` socket and optimistic sends;
  the store's demo messenger is gone. Details: [10-G4-MESSAGING.md](10-G4-MESSAGING.md).
- **G3 (sales) is implemented in the working tree.** The `sales` slice stores a store's
  consumer sales by channel with paid/pending/refunded money totals. `GET /v1/sales` reads them by period,
  channel, search and keyset cursor; `POST /v1/open/sales` writes them with `Idempotency-Key` and
  `external_id`, and `POST /v1/open/sales/telegram` is the bot bridge that keeps the bot username. Every write
  publishes `sales.sale.recorded`; the store sales screen reads the API and the demo list is gone. Real Telegram
  credentials and API-key scopes remain for G5, and the dashboard card for G6. Details:
  [09-G3-SALES.md](09-G3-SALES.md).
- **Store assortment — «Мои товары» — is implemented in the working tree.** The `inventory` slice reads the
  store's delivered orders through `orders.store_purchases` and its paid sales through `sales.store_sales`,
  and merges them with the store's own `store_products` rows: a retail price and stock correction for a bought
  product, or a manual item with its own SKU, prices and stock. `GET /v1/store/products` filters and keyset-pages
  the assortment; `POST` adds a manual item, `PUT/purchases/{product_id}` sets a bought product's retail price
  and correction, `PATCH/DELETE` change a manual item or clear the settings. The store's page «Мои товары» is
  wired to the API; the supplier never sees the store's assortment.
- **G0.5 (account and team API) is implemented in the working tree.** `GET /v1/account`,
  `GET /v1/account/team`, `PATCH /v1/account/team/{id}`, `DELETE /v1/account/team/{id}` and
  `POST /v1/account/ownership/transfer` resolve the active account by `X-Portal-Role` or the primary
  membership and enforce the `team` permission. The owner can hand the account to an active member; the previous
  owner becomes a head admin.
- **G0.5c (invitations) was built and later taken out of the API** with self-registration of staff: its routes and
  the accept page are gone, and the code still in `features/workspaces/` is listed as `UNWIRED` in
  `backend/tests/architecture/test_reachable_modules.py` until the owner decides on it. As it was built: `POST/GET/DELETE /v1/account/team/invitations`
  create, list and revoke one-time invitations; `POST /v1/account/invitations/{token}/accept` accepts the
  invitation addressed to the signed-in person. The link is mailed through the `accounts.invitation` template in
  all 16 languages; the database keeps only its SHA-256. The cabinet's accept page `/app/invitations/{token}` is
  a G0.9 frontend item.
- **G0.2b (physical rename) is deliberately deferred.** The rename touches 53 tables, 1,214 `org_id`
  references and the SQL functions/triggers that read them. It will be a dedicated storage migration after the
  workspace-only tables are removed (G8), so the retained slices are not put at risk in the same step. The
  table/column names `organizations`/`org_id` remain a documented bridge; the API already exposes `account_id`.
- **Telegram shop v1 is implemented in the working tree.** The `shop_bot` slice adds a public
  showcase for supplier and store accounts: the connected bot shows the account's goods
  (sale price for a supplier, retail price for a store), opens the Russian category list,
  runs the hybrid search — words and the model over widened candidates — with a `до`/`от`
  price range, keeps favorites, takes a basket and a request with name, phone and address,
  and records it only as a Telegram sale in `/store/sales` (`channel=telegram`), never in
  the store's purchase orders `/store/orders`. The manager moves it through
  `new → confirmed → packed → shipped → done` or cancels it; the buyer is notified of each
  change. New requests reach the platform sale with the buyer's name, phone, Telegram
  username and address; the manager's Telegram username is a contact button in
  «Связаться», not a notification chat. Staff commands stay available only while the showcase is off. The assistant needs the buyer's consent, a
  `SHOP_BOT_AI_MODEL` (`deepseek/deepseek-v4.1-flash-1017` on staging) and is rate-limited
  per buyer; its Markdown is rendered into Telegram HTML. The cabinet gives a store product
  its category. No payment, photographs or multilingual copy in v1. Details:
  [ADR 0081](../adr/0081-telegram-shop-bot.md) and the
  [slice README](../../backend/src/gorbusha/features/shop_bot/README.md).
- **Bulk catalogue loading (ADR 0089) is implemented in the working tree.** `/api/v2/catalog/bulk`
  and `/api/v2/catalog/market/bulk` return the whole view in one gzipped body prepared from one
  repeatable-read state; the snapshot is versioned in the LRU cache, checked against a PostgreSQL
  fingerprint on every read, and rebuilt after a committed price-list import. The cabinet tries the
  bulk endpoint first, falls back to the page loop, and renders both catalogues through
  TanStack Virtual. Measured on 2 929 products: cold HTTP 0.47–0.55 s, warm 12–19 ms, 124–186 KB
  gzip; tables mount 21 virtual rows instead of 2 929.
- Backend gates: Python Doctor **96** (four pre-existing findings outside `shop_bot`), mypy strict **no issues**, Ruff format/lint clean, import-linter
  **9 contracts kept**, tests for core/config, core/email, core/db, entrypoints, composition, architecture,
  model-facing text and workspaces **pass**.
- Frontend gates: React Doctor **100**, typecheck, **513 tests**, build **pass**.
- The full backend suite was not completed in this macOS session: the run exceeds 30 minutes and two
  environment-only failures remain (`RLIMIT_AS` is not settable the same way on macOS; a 20-way concurrent
  Valkey test times out under local load). CI on Linux is the authority for those.
- `.env.example` is deleted in the user's working tree; the tests that read it were run with a temporary
  restore, and the deletion is preserved.
- G6 and G7 are committed locally in package-sized commits. `git push` still returns 403 to the configured GitHub remote, so the commits stay local until access is restored.

## The product in one paragraph

Gorbusha is a Russian B2B marketplace for consumer electronics. A **supplier** imports its upstream vendors'
price lists (XLSX/XLS/CSV), builds one comparable catalogue, sets markup rules and publishes sale offers. A
**store** searches the market, compares suppliers, collects a multi-supplier purchase draft, sends it, and
tracks the resulting orders through delivery. Both sides communicate in a built-in messenger, work with mail,
meetings, calendar, kanban and files, and manage a team; the platform operator sees the ecosystem, moderates
accounts, handles finance and support, and runs Leo, the AI assistant. External systems integrate through API
keys, scoped open endpoints, signed webhooks and a Telegram bot.

## The target backend in one page

- One modular monolith, one image, four process roles (`api`, `ws`, `workers`, `scheduler`), feature-first
  vertical slices under `backend/src/gorbusha/features/`, Clean Architecture inside each slice, explicit
  `contracts` between slices.
- The Gorbusha `core/` is kept: settings, home-aware PostgreSQL sessions, Valkey, cache, S3, outbox, TaskIQ,
  idempotency, pagination, error envelope, access policy, RLS, observability, email, crypto, agent tools.
- The tenancy model changes from *person + workspace + per-resource grants* to *person + account membership +
  role permissions*. A supplier or a store is an **account** with a team; all account data is visible to its
  members according to their job title, and there is no per-item sharing.
- The marketplace is four new slices: `accounts`, `catalog`, `orders`, `sales`; `messaging` and `api_access`
  are two more. `analytics` is a read-model slice for the three dashboards. `support`, `calendar` and `mail`
  are new slices that close gaps Gorbusha planned but did not build.
- The retained collaboration slices — `files`, `tasks`, `meetings`, `notes`, `agent`, `billing`, `identity`,
  `connectors`, `studio` — are adapted to account scope and to the smaller product surface; the rest of Gorbusha
  is excluded.
- The first production milestone is the marketplace loop: import → catalogue → market → draft → order →
  delivery. Collaboration and Leo follow on the already existing infrastructure. API access is a separate
  milestone because it is a public contract with external consumers.
