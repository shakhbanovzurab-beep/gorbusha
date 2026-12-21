# Gorbusha frontend: functional audit

- **Status:** complete for the working tree of 2026-11-22. The frontend is the source of functional
  requirements; this document records what it does, not what Gorbusha used to do.
- **Method:** every route table, page module, feature slice, `domain/`, `model/`, `api/` and `mocks/` layer of
  `frontend/` was read; the generated OpenAPI types were compared with the calls the client makes; the
  repository's own architecture rules were checked by `npm run doctor -- --score` (result: **100**).
- **Not a UI review.** Visual quality, i18n wording and component composition are not re-audited here except
  where they carry a backend requirement.

## 1. Actors and terms

The demo data uses the word "supplier" for two different things. The target model separates them.

| Term | Meaning | Evidence |
|---|---|---|
| **Person** | A human account: email, password, sessions, profile, language, time zone, data home. One person may have several portal roles. | `features/identity`, `features/settings/ui/account` |
| **Platform operator (admin)** | The person who runs Gorbusha: ecosystem dashboard, accounts, finance, AI models, LiveKit, support. | `features/admin-*`, `app/routes/admin-panel.ts` |
| **Supplier account** | A company that sells on Gorbusha. It owns price lists, a catalogue, markup rules, sale offers, incoming orders and its own team. | `/app/*`, `features/products`, `features/prices`, `features/commerce`, `features/stores` |
| **Store account** | A company that buys on Gorbusha. It owns purchase drafts and orders, its own sales channels and its own team. | `/store/*`, `features/store-*` |
| **Upstream vendor** | The source of a supplier's purchase prices inside a price list: a brand sheet, a country batch or a partner. It is *not* a platform account and has no login. | `features/prices/domain/contracts.ts` (`Supplier {id, name}`), `features/prices/data/demo-prices.ts` |
| **Offer** | One purchase price for one product from one upstream vendor, with country/category, stock (optional) and SKU (optional). | `PriceOffer`, `CatalogOffer` |
| **Listing** | What a supplier publishes to stores: its cheapest offer for a product plus the markup, i.e. the sale price. **The current demo store market reads the purchase price; the target API exposes the sale price.** | [06-DECISIONS.md](06-DECISIONS.md) GB-D3 |
| **Draft** | A store's editable multi-supplier basket. On send it becomes one order per supplier. | `features/store-orders/model/store.ts` (`splitDraft`) |
| **Order** | A purchase order from one store to one supplier. One canonical lifecycle, two role projections. | `features/commerce/domain/orders.ts`, `features/store-orders/domain/order.ts` |
| **Sale** | The store's own sale to a consumer, by channel: Telegram bot, site, retail, API. It is not a purchase order. | `features/store-sales/domain/sale.ts` |
| **Conversation** | A 1:1 chat between a supplier account and a store account, or a store/supplier with platform support. | `features/messenger`, `features/store-messenger` |
| **Team member** | A person in an account with a job title that carries permissions: head, buyer, analyst, assistant. | `features/settings/domain/team.ts` |
| **Portal role** | `supplier`, `store` or `admin`; derived from account memberships and the operator flag. Drives route guards. | `features/identity/domain/portal-role.ts`, `app/routes/guards.ts` |

**Resolution of the demo ambiguity.** The supplier cabinet shows a catalogue built from all demo price lists
and the store market shows the same rows. That is demo scaffolding, not a domain rule. The target model is:
each supplier account owns its own price lists and upstream vendors; a store sees the suppliers' published
listings, never another supplier's purchase prices or markup. The supplier's `stores` screen shows the store
accounts that ordered from *that* supplier.

## 2. Route inventory

### 2.1 Active routes

| Path | Panel | Page module | Slice | Data source today |
|---|---|---|---|---|
| `/app/login`, `/app/login/forgot`, `/app/login/reset` | auth | `pages/standalone/*` | `identity` | API + demo accounts |
| `/app/connect` | auth | `pages/standalone/connect` | `identity` | API |
| `/oauth/callback` | auth | `pages/standalone/oauth-callback` | `settings` (connectors) | API |
| `/app/dashboard` | supplier | `pages/user/dashboard` | `products` dashboard | `/v1/analytics/dashboard` |
| `/app/products` | supplier | `pages/user/products` | `products`, `prices` | Zustand demo store |
| `/app/stores` | supplier | `pages/user/stores` | `stores` | static demo |
| `/app/orders` | supplier | `pages/user/orders` | `commerce` | static demo |
| `/app/messages` | supplier | `pages/user/messages` | `messenger` | API + WS |
| ~~`/app/mail`~~ | supplier | — | — | **Removed in G8** (GB-D11): no provider confirmed; the contract stays for later. |
| `/app/meetings` | supplier | `pages/user/meetings` | `meetings`, `notes`, `calendar` | API for rooms, demo for schedule, notes API for recordings |
| `/app/calendar` | supplier | `pages/user/calendar` | `calendar` | `/v1/calendar/events` |
| `/app/kanban` | supplier | `pages/user/kanban` | `kanban` | `/v1/boards` |
| `/app/file-manager`, `/app/file-manager/folders/:folderId` | supplier | `pages/user/file-manager`, `pages/user/folder` | `file-manager` | API/mocks |
| `/app/support` | supplier | `pages/user/support` | `support` | `/v1/support/tickets` |
| `/app/upgrade` | supplier | `pages/user/upgrade` | `upgrade` | `/v1/billing/plans` + checkout mock |
| `/store/dashboard` | store | `pages/store/dashboard` | `store-dashboard` | `/v1/analytics/store` |
| `/store/suppliers` | store | `pages/store/suppliers` | `store-catalog` | static directory + demo catalogue |
| `/store/products` | store | `pages/store/products` | `store-catalog` | demo catalogue |
| `/store/orders` | store | `pages/store/orders` | `store-orders` | Zustand demo |
| `/store/sales` | store | `pages/store/sales` | `store-sales` | static demo |
| `/store/messages` | store | `pages/store/messages` | `messenger` | API + WS |
| ~~`/store/mail`~~ | store | — | — | **Removed in G8** (GB-D11), same decision as the supplier. |
| `/store/meetings` | store | `pages/store/meetings` | `meetings` | demo meetings |
| `/store/calendar` | store | `pages/store/calendar` | `calendar` | `/v1/calendar/events` |
| `/store/kanban` | store | `pages/store/kanban` | `kanban` | `/v1/boards` |
| `/store/file-manager`, `/store/file-manager/folders/:folderId` | store | `pages/store/file-manager`, `pages/store/folder` | `file-manager` | API/mocks |
| `/store/support` | store | `pages/store/support` | `support` | `/v1/support/tickets` |
| `/store/upgrade` | store | `pages/store/upgrade` | `upgrade` | `/v1/billing/plans` + checkout mock |
| `/admin/dashboard` | admin | `pages/admin/dashboard` | `admin-dashboard` | `/v1/admin/analytics/ecosystem` |
| `/admin/users`, `/admin/users/:id` | admin | `pages/admin/users`, `pages/admin/user` | `admin-users` | `/v1/admin/users` + demo fields |
| `/admin/billing` | admin | `pages/admin/billing` | `admin-billing` | `/api/admin/billing/*` mock |
| `/admin/ai-models` | admin | `pages/admin/ai-models` | `admin-ai-models` | `/v1/admin/ai-models*` |
| `/admin/livekit` | admin | `pages/admin/livekit` | `admin-livekit` | `/v1/admin/livekit*` |
| `/admin/support` | admin | `pages/admin/support` | `admin-support` | `/v1/admin/support/*` |
| `/app/meet/:token`, `/store/meet/:token` | both | `pages/standalone/meet` | `meetings` | LiveKit API |
| `/app/live/:token` | supplier | `pages/standalone/live` | `meetings` (broadcast) | LiveKit API |
| `/unauthorized` | all | `pages/standalone/unauthorized` | `identity` | — |

### 2.2 Implemented but not routed (orphaned)

These files exist and compile but no route mounts them. They are **not** requirements unless a routed screen
consumes them.

| Feature | Orphaned surface | Consumed by an active screen? |
|---|---|---|
| `notes` | `pages/user/notes`, `pages/user/note`, `features/notes/ui/note-detail` | **Partly**: `/app/meetings` reads `recentRecordings()` and links to `/app/notes/:id`, which no route serves. |
| `knowledge-base` | `pages/user/knowledge-base` | No |
| `studio` | `pages/user/studio` | No page; `/app/settings` Leo uses `studio/models` |
| `productivity` | `pages/user/productivity` | No |
| `hub`, `hubs` | `pages/user/hub`, `pages/user/hubs` | No; `UserPanelLeo` still imports hub helpers |
| `download` | `pages/user/download` | No |
| `chats` | `features/chats` | Only the Account › Messengers link UI is mounted; no chat screens |
| `workspace` | `features/workspace` | No workspace routes; meetings still imports `SharedMeetingsList` |
| `admin-plans` | `features/admin-plans` | No page; plans are read by `upgrade` |
| `admin-platform-prompts` | `features/admin-platform-prompts` | No page |
| `admin-errors`, `admin-apps`, `admin-profile`, `admin-workspaces` | leftover slices | No page |

The orphan list is a frontend cleanup task, not a backend requirement. Only the notes link is a live
inconsistency: the meetings screen produces links to a route that does not exist.

## 3. Screen-by-screen functional map

### 3.1 Authentication, shell and settings

| Surface | User scenarios | Reads / writes | Rules and edge cases | Backend need |
|---|---|---|---|---|
| Sign-in by email and password | A person signs in, is sent to the home of their first portal role; `next` is honoured only inside a role the person has. | `POST /v1/auth/login`, refresh cookie, `GET /v1/me`, `GET /v1/access/role`. | Multi-role person (`supplier` + `store`); wrong role is redirected to its own panel, not shown a foreign screen; admin has its own session fallback. | Identity reuse + portal-role route + account memberships. |
| Forgot / reset password | Request a link; the response never reveals whether the account exists; a one-time token sets a new password. | `POST /v1/auth/password/forgot`, reset token, `POST /v1/auth/password/reset`. | Development-only demo token endpoint; production sends email. | Identity reuse. |
| Shell | Sidebar, panel switcher by URL, command palette, language, theme, user menu, logout. | Session, profile, preferences (cookies/localStorage). | `data-content-padding`, panel detection. | Identity + accounts; no new backend for preferences. |
| Settings › Account | Avatar, name, display name, work role, time zone, e-mail, devices, delete account. | `PATCH /v1/me`, avatar upload, `GET /v1/me/devices`, `DELETE /v1/me/devices/{id}`, `POST /v1/me/deletion`. | Time zone follows the browser until fixed; deletion is confirmed by re-typing the email. | Identity reuse. |
| Settings › Team | List members, invite a person with a job title, edit a member, see the position/access matrix. | Account members and invitations. | Head cannot change their own position; job title defines permissions; invites by email. | **New**: accounts slice. |
| Settings › Privacy | Cross-border consent (only for the RU home), improve-models, share-location, keep meetings, analytics consent, full export. | `PATCH /v1/me`, `/v1/notes/settings`, export job. | Consent is a product decision; export archive is built asynchronously and e-mailed. | Identity + notes reuse. |
| Settings › Billing | Current plan, renewal, payment methods, invoice history, upgrade link. | Plan, cards, invoices, hosted portal. | Cards live at the acquirer; no card data in Gorbusha. | Billing adaptation. |
| Settings › Leo | Model choice, answer language/length, web/voice/knowledge switches. | `/v1/agent/settings`, studio models. | Models limited by the plan. | Agent + studio reuse/adapt. |
| Settings › API | Overview, keys, docs, request log, webhooks, Telegram, playground. | `/v1/api-access/{account}/*` (see §4.6). | Account isolation; secret shown once; scopes by role. | **Done in G5**: api_access slice and real settings. |
| ~~Account › Messengers~~ | Link Telegram, unlink; Slack proposal rows. | — | **Removed in G8** (GB-D11): no routed team-chat screens. |

### 3.2 Supplier panel

#### `/app/dashboard` — revenue dashboard

- **Shows:** revenue KPI for day/week/month/year with a previous-period delta and chart; average per day,
  orders, average order and catalogue freshness; ranked cards by store, category and product; widget visibility.
- **Reads:** `/v1/analytics/dashboard` through `features/products/model/supplier-dashboard.ts`; no demo records.
- **Actions:** change period, hide/show widgets (localStorage).
- **Business rule:** the supported dimensions are the ones the data has — period, store, product/category,
  order status and margin. The old employee/department/direction filters and cards are gone: no screen creates
  such attribution and orders carry no such fields (GB-D10). The API returns `dimensions: null` until the owner
  defines a source.
- **Backend need:** the `analytics` slice projects the day from orders, catalogue and sales; a nightly rebuild
  and reconciliation repair it from source.

#### `/app/products` — catalogue, price lists, markup, SQL, automation

- **Tabs:** Каталог, Прайсы, Наценки, SQL, Автоматизация.
- **Catalogue:**
  - one row per canonical product (key = `brand|normalized name`), every offer across imported price lists,
    cheapest first; markup applied; purchase, sale, margin, stock, updated date; expandable offers.
  - filters: search, categories, upstream vendors, stock, min price, max price, min offers, price list;
    sorts: name, price, margin, offers, updated; saved views (four system views + user views, currently
    session state); selectable columns; pagination by "show more"; bulk markup; per-product markup override.
  - export dialog: all/filtered/selected rows, field selection, XLSX (HTML table), CSV, Markdown, PDF (print).
  - product sheet: best purchase, sale, margin, offers, per-product markup, purchase price history by price
    list date.
- **Price lists:** upload several XLSX/XLS/CSV at once, assign an upstream vendor per file (or create one),
  comment; list of files with supplier, item count, upload date, status `processing|ready|failed`; open the
  list's products in the catalogue; replace a file; delete a file; export the list.
- **Markup:** rules with scope `all|category|supplier|product`, kind `percent|fixed`, value, active, priority;
  per-product overrides; precedence: override → product rule → category → supplier → all; rule CRUD, toggle,
  clear all overrides.
- **SQL:** a read-only PostgreSQL `SELECT` over the catalogue tables (`products` plus vendors, price lists,
  offers, aliases, markup and listings); joins, CTEs and aggregates are allowed, writes and system tables are
  not; results table and export in four formats.
- **Automation:** switches for auto-update, schedule (daily/6h/manual), recalc prices, rules for new products,
  price-change notifications with a threshold, new-vendor notifications; "Run now"; run history.
- **Current data source:** `features/prices/model/prices-store.ts` is a Zustand store with demo files and an
  artificial parser timer; `products/model/markup-store.ts` and `views-store.ts` are local; the dashboard
  widgets are localStorage.
- **Backend need:** the `catalog` slice (price lists, importer, canonical products, offers, markups, market
  listings, saved views, SQL, exports, automation settings/runs). See [04-API_CONTRACTS.md](04-API_CONTRACTS.md) §4.3.

#### `/app/stores` — client stores

- **Shows:** the stores that order from this supplier: name, city, address, contact, phone, e-mail, plan,
  monthly orders/revenue/products, registration date, status `active|pending|paused`, profile text; KPI cards;
  search by name/city/contact/e-mail/phone/profile; status and city filters; store sheet with metrics, contacts,
  plan and a mailto action.
- **Backend need:** `accounts` (store profiles/status/plan) + `orders` aggregates. "Products" is the number of
  distinct products the store ordered from this supplier; "revenue" is the sum of its non-cancelled orders.

#### `/app/orders` — incoming orders

- **Shows:** orders from stores: number, store, city, contact, phone, created date, status
  `new|processing|packed|shipped|delivered|cancelled`, payment `paid|pending`, delivery
  `pickup|courier|transport`, items (name, SKU, quantity, price), comment; KPI and per-tab counters; search over
  number/store/city/contact/item name/SKU; filters.
- **Actions:** move to the next status (`new→processing→packed→shipped→delivered`), cancel until delivered.
- **Rules:** status timeline, next-step label, totals/units computed; the order sheet links to the store chat.
- **Backend need:** `orders` slice with the supplier projection and a guarded state machine.

#### `/app/messages` — messenger

- **Shows:** conversation list with name, phone, online, unread, pinned, blocked; open chat with messages.
- **Message kinds:** text, image, video, document, audio, video note, location; reply, forward, edit (text,
  within one hour), delete one/many, reactions (one per person), pin a message, pin/block/delete a chat,
  unread counters, read receipts (one/two checks), attachments and voice recording.
- **Rules:** optimistic read receipt after ~1.4 s in the demo; blocked chats; forwarding copies content with
  `forwardedFrom`; search in the chat list.
- **Backend need:** `messaging` slice with conversations, messages, attachments, reactions, pins, read state,
  presence and a WebSocket. The demo has no API at all.

#### `/app/mail` and `/app/inbox` — mailbox

- **Shows:** account switcher, folders (inbox, drafts, sent, archive, trash, priority), pinned messages, labels,
  unread counters, message list, message view, attachments, thread count, reply bar, archive/trash/label actions,
  Leo's triage ("needs you", "fyi", "low"), Leo's summary/key points/next step/reply-by and a draft in the
  user's voice.
- **Reads:** local demo mails; `GET /api/mail/insights` (mock) for Leo's triage.
- **Missing in the UI:** connecting a mailbox; composing a new mail (the button has no handler); search.
- **Backend need:** `mail` slice over connected mailboxes (IMAP/SMTP or provider APIs) and `connectors` for the
  grant; Leo insights. **Open:** which providers are in scope (GB-D11).

#### `/app/meetings`, `/app/calendar`, `/app/kanban`, `/app/file-manager`, `/app/support`, `/app/upgrade`

- **Meetings:** live rooms (LiveKit), scheduled meetings from calendar, recent recordings from notes, join by
  link, call UI (chat, reactions, hands, recording, board, participants), broadcasts (`/app/live/:token`).
  The store panel reuses the same screens with a store-scoped base path and store demo data.
- **Calendar:** month/week/day, event CRUD, drag/resize, recurring events, several calendars, focus blocks,
  conference links, attendees. The current screen reads and writes `/v1/calendar/events`; recurrence and
  attendees are in the contract and tables but not yet in the UI.
- **Kanban:** boards, columns, cards, card panel, subtasks, comments, attachments, fields/stickers, stopwatch,
  timer, plan/fact, filters, board/list/table views. The screens call `/v1/boards`; the Jira dialog and mocks
  are gone (GB-D7). Boards are still personal, not account-shared.
- **File manager:** files/folders, grid/list, upload (multipart/presigned), star, move, duplicate, delete with
  Undo, "use with Leo", storage and knowledge quotas, sharing to a workspace (orphaned). Backend `files` exists.
- **Support:** user tickets with category, thread, attachments, statuses `open|awaiting_you|resolved`, rating,
  unread and system messages; a reply reopens a resolved ticket. Reads and writes
  `/v1/support/tickets`; opening a ticket marks it read.
- **Upgrade:** plan catalogue with Individual/Team/Enterprise tabs, current plan, comparison, seat note,
  checkout/sales inquiry. `/v1/billing/plans` exists; checkout is mock.

### 3.3 Store panel

#### `/store/dashboard`

- **Shows:** purchases for 7/30/90 days or all time with a previous-period delta and chart; active orders,
  supplier count, average order, out-of-stock positions; recent orders; top suppliers with amounts and order
  counts; catalogue categories; attention card (drafts, in-transit, out-of-stock).
- **Reads:** `/v1/analytics/store`; the daily spend points are the projection's `purchases` column, not a demo
  file.

#### `/store/suppliers`

- **Shows:** supplier directory cards: name, legal name, city, address, contact, phone, e-mail, specialization,
  description, since, rating, delivery days, minimum order, status `verified|new`, tags; stats (products,
  offers, price lists, minimum price, stock, updated); the supplier's products. Search, city filter, sort by
  rating/products/delivery/name; sheet actions "view products" and "write".
- **Backend need:** `accounts` (supplier profile + rating/delivery/min order/status) and `catalog` (market
  offers). The directory must include only active, published suppliers.

#### `/store/products`

- **Shows:** the market: product rows with best price, supplier, offer count, supplier count, stock, updated;
  filters (search, suppliers, categories, stock, price), sorts, grid/table, pagination; product sheet with
  offers, supplier card, quantity stepper and "add to order"; bulk add with quantity; a live draft strip.
- **Rules:** when a supplier filter is active, the row shows *that* supplier's offer, not the global cheapest;
  stock is the sum of known offers, `null` when no supplier reported a quantity.
- **Backend need:** `catalog` market projection (sale price, stock, supplier, category) + `orders` draft API.
  The store must never see purchase prices or markup.

#### `/store/orders`

- **Shows:** order list with number, supplier(s), created, expected, status `draft|sent|confirmed|shipped|
  delivered|cancelled`, payment, delivery, items, comment; counters; filter by status, supplier, search.
- **Draft editor:** lines grouped by supplier; quantity stepper; editable unit price; bulk quantity/remove;
  search in the draft; "send to supplier"; on send a mixed draft splits into one order per supplier; expected
  date +3 days.
- **Order sheet:** totals, items, timeline, supplier/contact, next status (`shipped→delivered`), cancel, write
  to supplier.
- **Rules:** a draft may collect goods from several suppliers; the price is editable in the demo; the order
  number is shared by both sides.
- **Backend need:** `orders` slice with drafts, split, price authority, reservations, state machine.

#### `/store/sales`

- **Shows:** sales with number, date, channel (`telegram|site|retail|api`), customer, items (SKU, name,
  quantity, price, cost), status `paid|pending|refunded`, margin, manager, bot username; KPIs (paid count,
  revenue, average, margin, pending, refunded, Telegram count/revenue/share); filters by period (7/30/all),
  channel, search; sale sheet.
- **Rules:** revenue/margin count only paid sales; Telegram sales show the bot username and a "configure bot"
  action that opens Settings › API.
- **Backend need:** `sales` slice with an ingestion path (open API, Telegram bot) and a read model. The demo
  has no way to create a sale; see GB-D5.

#### `/store/messages`

- Same messenger UI as the supplier, with conversations with suppliers and "Platform support"; conversation
  ids match the supplier directory; `?chat=<supplier id>` opens a conversation. The chat with support is a
  support conversation, not a supplier order chat.

#### `/store/mail`, `/store/meetings`, `/store/calendar`, `/store/kanban`, `/store/file-manager`,
`/store/support`, `/store/upgrade`

- The same shared screens as the supplier, with store-scoped paths and sample data. The store mailbox is
  `hello@technomir.ru`; the store calendar events are orders/deliveries/meetings; the store kanban is a
  procurement board; the store file manager is the same component.

### 3.4 Admin panel

| Screen | What it shows | Actions | Backend need |
|---|---|---|---|
| Dashboard | Ecosystem KPIs: stores (total/active/paused/pending/new), suppliers (total/verified), one order funnel (count, units, amount, statuses), catalog (products, in/out/no stock, suppliers, average price, categories), attention; top stores/suppliers; one recent-flow list; period 7/30/90/all. | Period. | `/v1/admin/analytics/ecosystem` behind the admin session. The two old order cards were the same orders seen from two sides; one funnel replaced them (GB-D10). |
| Users | One directory of suppliers and stores: person, kind, company, state, data home, created, last login; search by name/company/e-mail; filter by kind; detail with profile, sessions, sign-ins, spend, block/unblock. | Block/unblock; open detail. | `accounts` + identity; add `account_kind`, company, city, account detail. Account-level blocking needs a decision (GB-D9). |
| Billing | RUB KPIs, revenue chart, payment statuses, payouts, transactions, refunds, invoices. | Refund, download invoice, filter. | Billing/payments reuse; **new** admin finance read model. |
| AI models | Catalogue, provider credits/spend/forecast, defaults per role, tier decisions, enable/disable, add/check. | CRUD. | Studio/agent reuse. |
| LiveKit | Server/nodes/rooms/participants/egress; end room; disconnect participant. | Admin actions. | Meetings reuse. |
| Support | Three-pane operator inbox: conversations, status/assignee/priority, internal notes, canned replies, polling. | Reply, note, change status. | **Done in G7:** `/v1/admin/support/*` over the same ticket store as the user view; internal notes are invisible to the user. |

## 4. Cross-cutting business rules

### 4.1 Catalogue

- Canonical product key: brand + name, case-insensitive and whitespace-normalized. The same product across price
  lists is one row; every offer is kept.
- Category is derived from brand/name by a rule set (audio, wearables, tablets, laptops, desktops, phones,
  accessories, VR, smart home, glasses). The backend must own this classifier; the frontend copy is demo.
- Offer place is either an ISO country or a supplier-marked category with an emoji.
- Stock is optional; a product's stock is the sum of offers that reported it, `null` if none did.
- Price list kinds: `price` (full table), `preorder` (no stock/SKU), `stock` (availability list, no quantities).
- Imports are asynchronous: `processing → ready|failed`, with item count and an error report. A re-upload
  replaces the list's offers atomically.
- Markup precedence: per-product override → product rule → category rule → supplier rule → all rule; within a
  scope the highest priority wins.
- Sale price = `ceil(purchase × (1 + percent/100) / 50) × 50` (percentage markup rounds up to the
  nearest 50 roubles, ending in 00 or 50) or `round_half_up(purchase + fixed)`; never below zero.
  A zero percentage markup leaves the whole-rouble price unchanged.
- The supplier's catalogue is private. Only the derived listing (sale price, stock, SKU, category, supplier
  profile) is visible to stores.

### 4.2 Orders

Canonical statuses and projections:

| Canonical | Supplier label | Store label | Allowed next |
|---|---|---|---|
| `draft` | — | Черновик | `sent` (send), deleted |
| `sent` | Отправлен поставщику | Отправлен поставщику | `processing`, `cancelled` |
| `processing` | Подтверждён | Подтверждён | `packed`, `cancelled` |
| `packed` | Собирается | Собирается | `shipped`, `cancelled` |
| `shipped` | В пути | В пути | `delivered` |
| `delivered` | Получен | Получен | — |
| `cancelled` | Отменён | Отменён | — |

- A draft belongs to one store and may contain lines from many suppliers. Sending creates one order per
  supplier; the draft is marked `split` and hidden.
- The supplier's price is authoritative. A client may not submit an arbitrary price; a changed price is a
  `409 price_changed` with the current listing. The demo's editable price must be removed or restricted.
- Stock reservation: sending reserves quantity on the listing; cancellation releases it; delivery decrements
  the stock and releases the reservation. The importer overwrites stock, so reservations are tracked separately.
- Payment is informational (`pending|paid`); there is no order payment provider in the frontend.
- The order number is one sequence shared by both sides (`ЗК-#####`).
- Every transition writes an order event with the actor; the timeline and audit read it.
- Both sides listen to `GET /v1/orders/events` (SSE) and update an order's status and payment
  inline when the other side moves it; a reconnect refetches the list.

### 4.3 Sales

- A sale has a store, a channel, a customer name, items with sale price and cost, a status, an optional bot
  username and manager.
- Only paid sales count in revenue/margin; pending and refunded are counted separately.
- Sales arrive from the store's own channels. There is no manual sales UI. The open API and the Telegram bot
  are the only plausible sources (GB-D5).

### 4.4 Team and permissions

| Job title | cabinet | prices | orders | billing | team |
|---|---|---|---|---|---|
| head | ✓ | ✓ | ✓ | ✓ | ✓ |
| buyer | ✓ | ✓ | ✓ | — | — |
| analyst | ✓ | ✓ | — | — | — |
| assistant | ✓ | — | ✓ | — | — |

- The head is the account owner and cannot change their own position or leave without transferring ownership.
- Invitations are by e-mail with a one-time token and a job title.
- API keys and webhooks are account-level integrations; whether a non-head member may manage them is **open**
  (recommended: head only, permission `team`).

### 4.5 Messaging

- 1:1 conversations between accounts; support is a conversation with the platform.
- Message kinds and actions as in §3.2; edits are allowed for one hour; deletion is soft for the sender and
  visible as "deleted" to the other side; reactions are one per person per message; pins are per conversation.
- Read receipts: per user, last read sequence; the sender sees one check (delivered) or two (read).
- Presence: online/offline, ephemeral in Valkey.
- Blocking prevents new messages in both directions; deleting a conversation hides it for that account.

### 4.6 API access and open API

- Keys: `sk_live_sup_…` / `sk_test_store_…`; only a hash is stored; the prefix is shown in the list; the secret
  is returned once.
- Scopes: `catalog:read`, `prices:read|write`, `stock:read|write`, `orders:read|write`, `suppliers:read`
  (store only), `stores:read` (supplier only), `sales:read|write`. Role-forbidden scopes are
  rejected at creation.
- Rate limits: 60, 300, 600, 3000 requests/minute; over the limit `429 rate_limited` + `Retry-After`.
- Open API: `/v1/open/catalog/products`, `/catalog/stock`, `/prices`, `PUT /prices/{sku}`, `PUT /stock/{sku}`,
  `/orders` (GET/POST), `PATCH /orders/{id}`, `/suppliers`, `/stores`. Cursor pagination, `Idempotency-Key` on
  order creation.
- Webhooks: endpoint + events, HMAC-SHA256 signature `t=<unix>,v1=<hex>` over `<t>.<body>`, three attempts with
  backoff, delivery history with status/duration/attempt count.
- Telegram: bot token + chat id, events, webhook or polling mode, last update, pause/disconnect. The bot is a
  channel over the same API.
- Logs: every external call with key, method, path, status, duration, error code, request id, IP; retained for
  audit after key deletion.
- Playground: executes a safe request as a key and writes the same log.

### 4.7 Support

- Ticket statuses: `open` (waiting on support), `awaiting_you` (support replied), `resolved`.
- A reply to a resolved ticket reopens it; resolving/reopening adds a system message with an event code.
- Messages have author `you|support|system`; support messages carry the teammate name.
- Up to 5 attachments per message, 10 MB each; rating is asked once after resolution.
- Operator view adds internal notes, assignee, priority, canned replies and a status/assignee filter.
- Live updates: the user list polls and refreshes on open; the operator polls every 5 s. The backend serves
  both views from one ticket store; push (SSE/WebSocket) is an additive improvement.

### 4.8 Plans and billing

- Plans are a server-owned catalogue; the upgrade page shows the active plans, the current plan, a comparison
  and a seat note. Store accounts have a plan name in the store model (`Старт|Рост|Бизнес|Про`); the plan
  catalogue displayed by the upgrade page is the Gorbusha Individual/Team/Enterprise set. **These two
  enumerations must be unified** (GB-D8).
- Entitlements enforced today by the frontend: file storage GB, knowledge base MB (page not routed), meeting
  minutes per month, room participants. API access limits are per key, not plan-gated in the UI.
- Checkout goes to the acquirer's hosted page; custom plans use a sales inquiry; card data never reaches
  Gorbusha.

## 5. Data requirements

The entities below are inferred from the TypeScript contracts and the screens; the target tables are in
[03-ARCHITECTURE.md](03-ARCHITECTURE.md) §7.

| Area | Entities |
|---|---|
| Identity | person, profile, consents, sessions/devices, export job, deletion request, operator |
| Accounts | account (supplier/store), supplier profile, store profile, membership, invitation, plan link, account status |
| Catalogue | upstream vendor, price list, import run, canonical product, offer, markup rule, markup override, saved view, automation settings, automation run, market listing |
| Orders | order, order item, order event, draft (order with status draft), reservation, sequence |
| Sales | sale, sale item, channel, external id, manager |
| Messaging | conversation, participant/read state, message, attachment, reaction, pin, block, presence |
| API access | key, key scope, request log, webhook endpoint, delivery, Telegram connection |
| Support | ticket, ticket message, attachment, canned reply, operator assignment |
| Files | file, folder, upload, quota, held object |
| Tasks | board, column, task, placement, subtask, comment, attachment, sticker/value, clock |
| Meetings | room, call, participant, chat message, recording, board, broadcast |
| Notes | meeting session, transcript, note, finding, processing run, share link |
| Calendar | calendar, event, recurrence, attendee, external mapping |
| Mail | mailbox, message, thread, label, draft, insight |
| Billing | plan, subscription, payment, invoice, refund, promo code, usage |
| AI | thread, run, message, action, memory fact (if kept), model catalogue, prompt |
| Analytics | daily account metrics, daily ecosystem metrics, order funnel, catalog freshness |

## 6. API surface required

Detailed shapes are in [04-API_CONTRACTS.md](04-API_CONTRACTS.md). Grouped by owner:

| Owner | Routes the active frontend already calls or needs |
|---|---|
| `identity` | `/v1/auth/*`, `/v1/me*`, `/v1/access/role`, `/v1/admin/session` |
| `accounts` | `/v1/account*`, `/v1/account/team*`, invitations, `/v1/admin/accounts*` |
| `catalog` | `/v1/catalog/price-lists*`, `/v1/catalog/products`, `/v1/catalog/market`, `/v1/catalog/markup-rules*`, `/v1/catalog/views*`, `/v1/catalog/query`, `/v1/catalog/exports*`, `/v1/catalog/automation*` |
| `orders` | `/v1/orders*`, `/v1/orders/drafts*`, `/v1/orders/{id}/status` |
| `sales` | `/v1/sales*`, `/v1/open/sales*` |
| `messaging` | `/v1/conversations*`, `/v1/conversations/{id}/messages*`, `WS /v1/ws/messaging` |
| `api_access` | `/v1/api-access/{account}/*`, `/v1/open/*`, `/v1/telegram/webhook/{account}` |
| `files` | `/v1/files*`, `/v1/me/uploads*` (existing; account scope) |
| `tasks` | `/v1/boards*`, `/v1/tasks*` (existing; account scope) |
| `meetings` | `/v1/meetings/*` (existing; account scope, store base path) |
| `notes` | `/v1/notes/*`, `/v1/me/sessions/*` (existing; restore the meeting note route) |
| `calendar` | `/v1/calendar/events*` |
| `mail` | `/v1/mail/*` |
| `support` | `/v1/support/*`, `/v1/admin/support/*` |
| `billing` | `/v1/billing/plans`, `/v1/billing/checkout`, `/v1/billing/sales-inquiry`, `/v1/settings/billing`, `/v1/settings/usage`, `/v1/admin/billing*` |
| `analytics` | `/v1/analytics/dashboard`, `/v1/analytics/store`, `/v1/admin/analytics/ecosystem` |
| `agent` | `/v1/agent/*` (existing), tools for catalog/orders/messaging/accounts |
| `studio` | `/v1/studio/models`, `/v1/admin/ai-models*` (existing) |
| `admin` composition | `/v1/admin/users*`, `/v1/admin/livekit*`, `/v1/admin/support*` |

## 7. Gaps, inconsistencies and missing functionality

These are findings, not requests to change the frontend silently. Each has a decision in
[06-DECISIONS.md](06-DECISIONS.md).

| ID | Finding | Impact | Recommendation |
|---|---|---|---|
| G1 | Supplier dashboard breaks revenue down by employees/departments/directions, but no screen creates such attribution and orders have no such fields. | The widget cannot be truthful. | **Done in G6:** the dashboard reads `/v1/analytics/dashboard` with store, category and product dimensions; the unsupported dimensions are gone, and the API returns `dimensions: null` until the owner defines a source (GB-D10). |
| G2 | Store market reads the purchase price (`CatalogOffer.price`) and supplier, not the supplier's sale price. | Stores would buy at cost; margin is lost. | Backend market projection exposes the sale price; frontend data source swaps without UI change (GB-D3). |
| G3 | Admin dashboard treats "store orders" and "store purchases" as two flows and two datasets. They are one order seen from two sides. | Duplicate cards, double counting in the operator's head. | **Done in G6:** `/v1/admin/analytics/ecosystem` has one order funnel and one recent-flow list; an order is counted once (GB-D10). |
| G4 | Meetings links to `/app/notes/:id` and reads notes recordings, but no notes route is mounted. | Dead links; recordings cannot be opened. | Restore the note route or remove the link; keep `notes` as the recordings backend either way (GB-D7). |
| G5 | Sales has no creation path; channels are named but nothing ingests a sale. | The sales screen can only ever show demo data. | Add `sales` ingestion through the open API and Telegram bot (GB-D5). **Done in G5.** |
| G6 | No account onboarding or moderation UI: no registration route, no admin "create supplier/store", no approve/pause action. | Accounts cannot be created or moderated in production. | Define onboarding: operator-created accounts + invitations, self-service later; add admin endpoints and a minimal screen (GB-D9). |
| G7 | Team invitation adds a row locally; no e-mail, token or acceptance flow. | Invited people cannot join. | Accounts slice with one-time e-mail invitations. |
| G8 | API access path names the account (`supplier|store`) but the server must resolve it from the session; no account id is carried. | Risk of cross-account access. | Server resolves the account from the membership/portal role; the path value is a check, not a grant (GB-D6). |
| G9 | Automation "auto-update price lists" has no source: files are immutable uploads. | A scheduled re-parse would produce nothing new. | Implement settings, manual run, recalculation and notifications; add a source URL only if the owner defines one (GB-D10). |
| G10 | Account › Messengers links Telegram/Slack for team-chat commands, but no chats screens are routed. | Dead feature with backend cost. | Remove from the UI or scope it as a later integration (GB-D11). |
| G11 | Orphaned slices (`knowledge-base`, `studio` page, `hubs`, `productivity`, `download`, `chats`, `workspace`) still compile and pull infrastructure. | Confuses implementation and inflates the bundle. | Delete or quarantine in a frontend cleanup package; do not build backend for them. |
| G12 | Registration is closed (redirect to login), but stores/suppliers need an entrance. | No self-service growth. | Open decision: operator onboarding now, public registration later (GB-D9). |
| G13 | Store plan enumeration (`Старт|Рост|Бизнес|Про`) and billing plan catalogue (Individual/Team/Enterprise) are different sets. | The store's plan cannot be looked up in the catalogue; upgrade shows unrelated plans. | One plan catalogue with Gorbusha names and audiences (GB-D8). |
| G14 | A store can edit unit prices in a draft without any server-side authority. | Price manipulation; supplier sees arbitrary prices. | Server revalidates against the listing and rejects a changed price unless a negotiation flow is defined (GB-D4). |
| G15 | API keys are visible to any team member who opens Settings › API. | A buyer could issue a full-access key. | Gate API access by `team`/head permission (GB-D6). |
| G16 | No notification surface for order status, support replies, webhook failures or low stock. | Users must poll screens; failures stay invisible. | Outbox events now; in-app/email/Telegram notifications as a later package (GB-D10). |
| G17 | Store calendar and meetings use static demo data; the store has no notes/recordings. | Store users see meetings that do not exist. | Calendar slice with store scope; meetings store scope; no notes for stores unless defined (GB-D7). |
| G18 | File manager carries Gorbusha plan/Leo/workspace concepts (knowledge quota, workspace sharing) that Gorbusha does not expose. | Dead quotas and dead share paths. | Keep storage quota and "use with Leo"; drop knowledge/workspace sharing (GB-D7). |
| G19 | `commerce` and `store-orders` implement two order models with different statuses. | Two sources of truth, incompatible transitions. | One `orders` slice with canonical statuses and two projections (GB-D4). |
| G20 | `messenger` and `store-messenger` duplicate the chat store and types. | Two implementations, no real-time. | One `messaging` slice; one API-backed `features/messenger` with the messaging socket (GB-D4). **Done in G4.** |

## 8. End-to-end user scenarios

### S1 — Supplier imports a price list and publishes prices

1. The supplier opens Products → Import, drops one or more XLSX/XLS/CSV files.
2. For each file they choose an upstream vendor or create one, add a comment and submit.
3. The API stores the file (S3), creates a `price_list` in `processing`, and enqueues a parse task.
4. The worker parses by kind, validates rows, upserts canonical products and offers, counts items, recomputes the
   supplier's listings and marks the list `ready` (or `failed` with an error report).
5. The catalogue shows the new offers; markup rules produce sale prices; the market feed updates.
6. Failure: an unsupported file, a missing column or an unreadable workbook marks the list `failed`; the supplier
   can replace or delete it. The error is visible in the API and the price list row.

### S2 — Store finds a product and sends a multi-supplier draft

1. The store opens the market, filters by category/price/stock/supplier and sorts.
2. They open a product, see offers from several suppliers, pick a quantity and add to the draft.
3. They repeat with products from other suppliers; the draft groups lines by supplier and shows subtotals.
4. They adjust quantities; the server (not the client) owns the unit price.
5. They send the draft. The server validates listings, reserves stock, creates one `sent` order per supplier,
   marks the draft `split`, and emits `order.created` per supplier.
6. The store sees the sent orders; each supplier sees only its own order as `sent/new`.

### S3 — Supplier processes an order to delivery

1. The supplier sees the new order, opens it, accepts it (`processing`), packs it (`packed`), hands it to
   delivery (`shipped`) and marks it delivered (`delivered`).
2. Every transition is checked against the state machine, records an event with the actor, emits
   `order.status_changed`, and reserves/decrements stock at the defined points.
3. The store sees the same order with its own labels; the timeline matches.
4. A cancellation before delivery releases the reservation and emits the event.

### S4 — Store records sales from its channels

1. The store's site, CRM or Telegram bot calls `POST /v1/open/sales` with an idempotency key, or the bot sends a
   sale command.
2. The server stores the sale and items with cost, deduplicates by external id, and updates the store's sales
   read model.
3. The store dashboard shows revenue/margin by channel; Telegram sales show the bot username.
4. A refund or status change updates the totals.

### S5 — Supplier and store resolve a question in the messenger

1. From an order or the supplier directory, the store opens a conversation.
2. Messages, images, documents and voice notes are uploaded through the files flow and sent as message
   attachments.
3. The other side receives the message over the WebSocket, sees presence and read receipts, reacts, replies or
   pins it.
4. Blocking or deleting a conversation behaves as defined; support conversations go to the support inbox.

### S6 — An external service integrates through the API

1. The account head creates a key with the least scopes and a rate limit; the secret is shown once.
2. The service calls `/v1/open/catalog/products` and `/v1/open/orders` with `Authorization: Bearer`.
3. Every call is rate-limited, scope-checked, account-isolated and logged.
4. The service registers a webhook for `order.created`; Gorbusha signs and delivers it, retries failures and
   shows the delivery history.
5. A supplier's Telegram bot uploads stock and prices; a store's bot receives price lists and creates orders.

### S7 — A team member joins with limited rights

1. The head invites a buyer by e-mail with the `buyer` job title.
2. The invited person accepts, gets a membership and sees the supplier panel with cabinet/prices/orders rights,
   but no billing/team/API access.
3. Removing the member ends access at the next request; content they created stays with the account.

### S8 — The operator runs the platform

1. The operator sees the ecosystem dashboard with both account bases, the order funnel, catalogue health and
   attention signals.
2. They search accounts, open one, block or unblock it; the action is audited.
3. They review finance, refund a payment, manage AI models and LiveKit, and answer support tickets.

### S9 — Retained collaboration

1. A store schedules a meeting in the calendar; the meeting appears in the store's meetings and the supplier's
   if invited.
2. A call runs on LiveKit; participants chat, raise hands, record; the recording and notes land in files/notes
   for the account that owns the room.
3. The team tracks procurement on a kanban board, stores documents in the file manager, and uses Leo for
   questions over the account's accessible data.

## 9. Non-functional requirements inferred from the frontend

| Axis | Requirement | Evidence |
|---|---|---|
| Latency | Catalogue filters, orders, conversations and dashboards feel instant; p95 API ≤ 300 ms for cabinet reads. | TanStack Query, polling, optimistic UI, `createPollingResource`. |
| Pagination | Market/catalogue/orders/logs must page; the UI has "show more" and cursor-friendly lists. | `CatalogTab`, `ProductsScreen`, `LogsTab`. |
| Real-time | Messages, read receipts, presence; support replies; order status changes should arrive without reload. | Messenger read receipts, support doc, order flows. |
| Bulk operations | Bulk markup, bulk add to draft, bulk quantity, bulk delete messages, batch task delete. | UI toolbars. |
| Files | Presigned multipart uploads, large files, image/video/audio previews, 10 MB support attachments. | `lib/uploads`, messenger, support docs. |
| Idempotency | Order creation from API, message send, payments, imports. | Open API doc, UI retries. |
| Isolation | A supplier never sees another supplier's purchase prices; a store never sees cost/markup; API keys are account-scoped. | Domain separation, API doc. |
| Audit | Order transitions, account blocks, API key changes, team changes, refunds. | Admin screens, API log. |
| Localization | Supplier panel in 16 languages; store/admin in Russian; backend errors are codes + i18n. | `i18n/`, `CLAUDE.md` language rule. |
| Time zones | Person's zone for display; business zone (Europe/Moscow) for daily/monthly totals. | `ADR 0058`, dashboards. |
| Data homes | The frontend exposes `Me.home` and cross-border consent; keep the home-aware core. | `features/settings/ui/privacy`. |

## 10. Traceability summary

| Product capability | Frontend evidence | Target backend slice |
|---|---|---|
| Auth, profile, sessions, export/deletion | `features/identity`, `settings/ui/account`, `settings/ui/privacy` | `identity` |
| Portal roles and account membership | `identity/domain/portal-role.ts`, `settings/ui/team` | `accounts` |
| Price import and catalogue | `features/prices` | `catalog` |
| Markup, SQL, exports, saved views, automation | `features/products` | `catalog` |
| Market and supplier directory | `features/store-catalog` | `catalog` + `accounts` |
| Supplier client stores | `features/stores` | `accounts` + `analytics` |
| Incoming orders | `features/commerce` | `orders` |
| Purchase drafts and orders | `features/store-orders` | `orders` |
| Sales | `features/store-sales` | `sales` |
| Messaging | `features/messenger` (one API-backed store) | `messaging` |
| API access | `features/api-access` | `api_access` |
| Dashboards | `features/products/ui/dashboard-*`, `features/store-dashboard`, `features/admin-dashboard` | `analytics` |
| Mail | `features/mail` | `mail` |
| Meetings, rooms, broadcasts | `features/meetings` | `meetings` |
| Recordings and notes | `features/notes`, `features/meetings/model/meetings-resource.ts` | `notes` |
| Calendar | `features/calendar` | `calendar` |
| Kanban and tasks | `features/kanban` | `tasks` |
| Files | `features/file-manager` | `files` |
| Support | `features/support`, `features/admin-support` | `support` |
| Plans, checkout, invoices | `features/upgrade`, `features/settings/ui/billing`, `features/admin-billing` | `billing` |
| Leo | `features/leo`, `features/settings/ui/leo` | `agent` + `studio` |
| Admin AI models and LiveKit | `features/admin-ai-models`, `features/admin-livekit` | `studio` + `meetings` |
| Admin accounts | `features/admin-users` | `accounts` + `identity` |
| Admin support | `features/admin-support` | `support` |
