# Gorbusha backend API contracts

- **Status:** target contract. Supersedes the sample `/api/*` paths in `frontend/docs/` and the mocks in
  `frontend/src/features/*/mocks/` when a slice ships.
- **Conventions:** §1. Per-slice routes: §2–§16. Open API and webhooks: §17. WebSocket: §18. Coded errors:
  §19.
- **Source of truth in code:** FastAPI routes and Pydantic models. The generated TypeScript client
  (`frontend/src/lib/api/generated/schema.d.ts`) is regenerated from `backend/openapi.json`; a stale client
  fails `tooling/api-types.test.ts`.
- **Compatibility:** changes are additive. A breaking change needs a new version and a migration plan.

## 1. Common conventions

### 1.1 Authentication

| Caller | Mechanism |
|---|---|
| Browser | `Authorization: Bearer <access token>` (short-lived, in memory) + `HttpOnly` refresh cookie; `X-CSRF-Token` on refresh |
| Open API | `Authorization: Bearer sk_live_…` / `sk_test_…` |
| WebSocket | `POST /v1/ws/tickets` → short-lived ticket, then `hello {ticket}` or a bearer frame |
| Admin | operator session cookie (identity) |
| Provider webhooks | provider-specific signature (LiveKit, payments, Telegram) |

### 1.2 Request and response rules

- JSON, UTF-8, snake_case.
- Error: `{"error": {"code": "order_status_changed", "request_id": "…"}, "detail": …}`.
- Collections: `{"items": [...], "next_cursor": "…" | null}`; `limit` 1–100 unless declared; unknown cursor 422.
- Idempotency: `Idempotency-Key` on retryable unsafe writes; a retry returns the stored status/body; the same key
  with a different fingerprint is 422.
- Concurrency: `version` or `revision` on mutable aggregates; a stale write is 409 with the current value.
- Money: billing uses integer minor units (`amount_cents`) and `currency: "RUB"`. Catalogue and order prices use
  whole rubles (`price`, `unit_price`, `total`) because the product's domain and UI are whole-ruble amounts; a
  future currency adds a currency field without changing the unit.
- Time: ISO 8601 UTC; dates `YYYY-MM-DD`; the business zone for daily totals is `Europe/Moscow`.
- Pagination: keyset cursors; no offset except where the UI already uses it (native compatibility, if kept).

### 1.3 Permission matrix

| Permission | Routes |
|---|---|
| `cabinet` | reads of dashboard, catalog, orders, conversations, files, tasks, meetings, calendar, mail, support |
| `prices` | supplier price lists, markup, views, SQL, exports, automation; store market/supplier reads |
| `orders` | drafts, order transitions, sales reads/ingestion |
| `billing` | billing/plan/payment/invoices |
| `team` | team, invitations, API keys/webhooks/Telegram |

Every account route resolves the active account from the session; a route that names an account verifies it.

## 2. Identity

| Method | Path | Body / query | Response |
|---|---|---|---|
| POST | `/v1/auth/login` | `{email, password, captcha_token?}` | `TokenResponse {access_token, token_type, expires_in}` + refresh cookie |
| POST | `/v1/auth/refresh` | CSRF header + cookie | `TokenResponse` |
| POST | `/v1/auth/logout` | — | 204 |
| GET | `/v1/auth/me` | — | native-compatible person (kept; the cabinet uses `/v1/me`) |
| GET | `/v1/me` | — | `Me` (person profile, consents, home, accounts) |
| PATCH | `/v1/me` | profile fields | `Me` |
| PUT/DELETE | `/v1/me/avatar` | image / — | `Me` |
| POST | `/v1/me/password` | `{current_password, new_password}` | 204 |
| GET | `/v1/me/devices` | — | `{items: Device[]}` |
| DELETE | `/v1/me/devices/{id}` | — | 204 |
| POST | `/v1/me/devices/sign-out-others` | — | 204 |
| POST | `/v1/me/deletion` | `{email, password?}` | 202 |
| POST | `/v1/me/exports` | — | `{job_id, state}` |
| GET | `/v1/me/exports/latest` | — | `{state, download_url?, size_bytes?, download_expires_at?}` |
| GET | `/v1/me/sessions` | — | native-compatible recordings (notes) |
| GET | `/v1/me/messenger-links` | — | **open**: only if GB-D11 keeps team-chat links |
| GET | `/v1/access/role` | — | `{role, roles, home}` |
| POST | `/v1/auth/password/forgot` | `{email}` | 202 |
| POST | `/v1/auth/password/reset` | `{token, password}` | 204 |

**`/v1/access/role`** returns the portal role(s) of the authenticated person. It is separate from `/v1/me`
because the frontend guards need it before rendering a panel. `roles` is ordered; `home` is the first role's
home. A person with no account and no operator flag gets 403 `no_portal_access`.

## 3. Accounts and team

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/v1/account` | — | `Account` (id, kind, name, legal_name, city, address, contact, phone, email, status, plan, since) |
| PATCH | `/v1/account` | company fields | `Account` (requires `team`; supplier profile fields require `prices` or `team`) |
| GET | `/v1/account/team` | — | `{items: Member[], permissions: PermissionMatrix}` |
| PATCH | `/v1/account/team/{membership_id}` | `{job_title}` | `Member` |
| DELETE | `/v1/account/team/{membership_id}` | — | 204 |
| POST | `/v1/account/team/invitations` | `{email, job_title}` | `{invitation_id, expires_at}` (202, e-mail sent) |
| GET | `/v1/account/team/invitations` | — | `{items: Invitation[]}` |
| DELETE | `/v1/account/team/invitations/{id}` | — | 204 |
| POST | `/v1/account/invitations/{token}/accept` | `{name?, password?}` | `{account, membership}` |
| POST | `/v1/account/ownership/transfer` | `{membership_id}` | 204 |
| GET | `/v1/admin/accounts` | `?kind=&q=&status=&cursor=&limit=` | `{items: AdminAccount[], next_cursor}` |
| GET | `/v1/admin/accounts/{id}` | — | `AdminAccountCard` |
| POST | `/v1/admin/accounts` | company + owner + kind | `AdminAccount` (onboarding; GB-D9) |
| PATCH | `/v1/admin/accounts/{id}` | `{status, plan_id, directory_status?}` | `AdminAccount` |
| POST | `/v1/admin/accounts/{id}/block` | `{reason_code}` | 204 |
| POST | `/v1/admin/accounts/{id}/unblock` | `{reason_code}` | 204 |
| POST | `/v1/admin/accounts/{id}/payment-received` | — | 204; a `pending` account becomes `active`, a repeat changes nothing, another state is 409 `account_state_conflict` ([ADR 0123](../adr/0123-stores-pay-in-cash-and-access-follows-the-account.md)) |

**`Me.accounts`:** `{account_id, kind, status, name, job_title, is_owner}` for each active membership.
**Admin account actions:** block/unblock are implemented in G0.4; the operator freezes one account without
touching the person's other account, the action is audited, and a frozen account loses the portal and the
team API. The admin account list/detail, onboarding and approve/pause actions remain for the account
moderation package (GB-D9).

**`Member`:** `{id, user_id, full_name, email, job_title, is_owner, state, created_at}`.
**`PermissionMatrix`:** the five permissions and the job titles that carry them.
**Rules:** the last head cannot be removed or demoted; an invitation is one-time, bound to the e-mail, expires
in 7 days; a removed member loses access at the next request; their created content stays with the account.

## 4. Catalog

### 4.1 Price lists

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/v1/catalog/price-lists` | `?kind=&vendor_id=&status=` | `{items: PriceList[]}` |
| POST | `/v1/catalog/price-lists` | `{vendor_id, kind, upload_id, comment}` | `PriceList` (202, `processing`) |
| GET | `/v1/catalog/price-lists/{id}` | — | `PriceListDetail` (items count, error report, import runs) |
| PUT | `/v1/catalog/price-lists/{id}/file` | `{upload_id}` | `PriceList` (202, replaces on the next parse) |
| PATCH | `/v1/catalog/price-lists/{id}/vendor` | `{vendor_id}` | `PriceList` (moves the list and its offers) |
| DELETE | `/v1/catalog/price-lists/{id}` | — | 204 |
| GET | `/v1/catalog/vendors` | — | `{items: Vendor[]}` |
| POST | `/v1/catalog/vendors` | `{name}` | `Vendor` |

**`PriceList`:** `{id, vendor_id, vendor_name, kind, file_name, file_size, comment, items_count, uploaded_at,
status, error_code?}`. `kind`: `price|preorder|stock`.
**Upload flow:** the client asks `/v1/me/uploads` for a `price_list` object (up to 100 MiB), uploads to S3, then
calls `POST /v1/catalog/price-lists` with the upload id. The server claims the upload in the caller's
transaction, creates the list and queues `catalog.parse_price_list` on `bulk`. `GET /v1/catalog/price-lists/{id}`
shows the latest import runs and row errors.

### 4.2 Catalogue (supplier)

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/v1/catalog/products` | `?q=&categories=&vendors=&stock=all|in|out&min_price=&max_price=&min_offers=&price_list_id=&sort=name|price-asc|price-desc|margin-desc|offers-desc|updated-desc&cursor=&limit=` | `CatalogPage {items: CatalogRow[], next_cursor, totals}` |
| GET | `/api/v2/catalog/bulk` | — (gzip negotiated) | `CatalogBulk {items: CatalogRow[], totals, facets}`; `ETag`, `X-Catalog-Snapshot-Version`, `-Age`, `-Source`, `-Items` |
| GET | `/v1/catalog/products/{key}` | — | `CatalogProductDetail {product, offers, markup, purchase, sale, margin, history}` |
| POST | `/v1/catalog/products/{key}/override` | `{kind: percent|fixed, value}` | `CatalogRow` |
| DELETE | `/v1/catalog/products/{key}/override` | — | `CatalogRow` |
| POST | `/v1/catalog/products/overrides` | `{keys: string[], kind, value}` | `{updated: number}` (bulk) |
| DELETE | `/v1/catalog/products/overrides` | — | 204 (clear all) |

**`CatalogRow`:** `{key, name, brand, storage, category, offers_count, best_offer, purchase, sale, margin,
margin_percent, markup, stock, updated_at}`. `best_offer` is `{id, vendor, country?, category_emoji?, price,
stock, sku, uploaded_at}`. **No store may call this route.**

### 4.3 Market (store)

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/v1/catalog/market` | `?q=&suppliers=&categories=&stock=all|in|out&min_price=&max_price=&sort=name|price-asc|price-desc|offers-desc|stock-desc|updated-desc&cursor=&limit=` | `MarketPage {items: MarketRow[], next_cursor, totals}` |
| GET | `/api/v2/catalog/market/bulk` | — (gzip negotiated) | `MarketBulk {items: MarketRow[], totals, facets}`; same snapshot headers |
| GET | `/v1/catalog/market/{product_id}` | — | `MarketProduct {product, offers: MarketOffer[], supplier}` |
| GET | `/v1/catalog/market/facets` | `?q=&suppliers=&categories=` | `{categories: Facet[], suppliers: Facet[], price: {min,max}}` |
| GET | `/v1/catalog/market/suppliers` | — | `{items: MarketSupplier[]}` (real directory with range and terms) |

**`MarketRow`:** `{product_id, key, name, brand, category, price (sale), stock, supplier: {id, name, city,
rating, delivery_days, min_order, status}, offers_count, supplier_count, updated_at}`. The price is the
supplier's sale price; purchase price and markup are never selected.

### 4.4 Markup, views, SQL, exports, automation

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/v1/catalog/markup-rules` | — | `{items: MarkupRule[]}` |
| POST | `/v1/catalog/markup-rules` | `{scope, target, kind, value, active, priority}` | `MarkupRule` |
| PATCH | `/v1/catalog/markup-rules/{id}` | fields | `MarkupRule` |
| DELETE | `/v1/catalog/markup-rules/{id}` | — | 204 |
| POST | `/v1/catalog/markup-rules/{id}/toggle` | — | `MarkupRule` |
| GET | `/v1/catalog/views` | — | `{items: SavedView[]}` |
| POST | `/v1/catalog/views` | `{name, filters, sort}` | `SavedView` |
| DELETE | `/v1/catalog/views/{id}` | — | 204 |
| POST | `/v1/catalog/query` | `{sql}` | `SqlResult {columns, rows, error, duration_ms}` |
| POST | `/v1/catalog/exports` | `{scope: all|filtered|selected, keys?, filters?, fields, format}` | `{export_id, state, download_url?}` |
| GET | `/v1/catalog/exports/{id}` | — | `{state, download_url?, size_bytes?}` |
| GET | `/v1/catalog/automation` | — | `AutomationSettings + {runs: Run[]}` |
| PATCH | `/v1/catalog/automation` | settings | `AutomationSettings` |
| POST | `/v1/catalog/automation/run` | — | `{run_id}` (202) |
| GET | `/v1/catalog/automation/runs` | `?cursor=` | `{items: Run[], next_cursor}` |

**SQL:** one read-only `SELECT`/`WITH` over the catalogue tables: `products` (the view with
`name, brand, category, best_price, best_supplier, country, offers_count, stock, markup, sale_price, margin,
updated_at`), `catalog_products`, `catalog_product_aliases`, `product_offers`, `vendors`, `price_lists`,
`price_list_imports`, `markup_rules`, `markup_overrides`, `market_listings`, `catalog_views`,
`catalog_exports`, `catalog_automation`, `catalog_runs`, `analytics_catalog_health`. Joins, CTEs and aggregates are
allowed; writes, DDL, comments, schema-qualified/system tables, escape strings and functions outside the closed list of
[ADR 0116](../adr/0116-sql-console-closed-function-list.md) are refused. The
statement runs in a read-only transaction, row-level security supplies the account predicate, and the result is
capped at 1 000 rows and 4 MB. An error is a 200 with `error` text (the UI renders it) or a 422 for a malformed body;
keep one shape.

**Export:** `xlsx|csv|md|pdf`; small exports stream synchronously; large ones return a job and a signed URL.
The UI can keep building small files client-side; the server export is the source for large sets.

## 5. Orders

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/v1/orders` | `?status=&q=&supplier_id=&store_id=&since=&cursor=&limit=` | `{items: OrderCard[], next_cursor, totals}` |
| GET | `/v1/orders/events` | — | SSE of `order.created` and `order.status_changed` frames `{order_id, status, payment}` for the active account |
| GET | `/v1/orders/{id}` | — | `Order` |
| GET | `/v1/orders/{id}/events` | — | `{items: OrderEvent[]}` |
| POST | `/v1/orders/drafts` | `{comment?}` | `Draft` |
| GET | `/v1/orders/drafts` | — | `{items: Draft[], active_id}` |
| GET | `/v1/orders/drafts/{id}` | — | `Draft` |
| PATCH | `/v1/orders/drafts/{id}` | `{comment?, delivery_kind?}` | `Draft` |
| DELETE | `/v1/orders/drafts/{id}` | — | 204 |
| POST | `/v1/orders/drafts/{id}/items` | `{listing_id, quantity}` | `Draft` (merges the same product+supplier) |
| PATCH | `/v1/orders/drafts/{id}/items/{item_id}` | `{quantity}` | `Draft` |
| DELETE | `/v1/orders/drafts/{id}/items/{item_id}` | — | `Draft` |
| POST | `/v1/orders/drafts/{id}/send` | `{idempotency_key?}` | `{orders: Order[]}` (201) |
| PATCH | `/v1/orders/{id}/status` | `{status, expected_status}` | `Order` |
| POST | `/v1/orders/{id}/cancel` | `{reason?}` | `Order` |
| DELETE | `/v1/orders/{id}` | — | 204 (hides the order on the caller's side only) |
| POST | `/v1/orders/bulk/delete` | `{ids: UUID[]}` | `{deleted}` (caller's side only) |
| POST | `/v1/orders/bulk/transition` | `{ids: UUID[], status}` | `{updated, skipped}` |

**`OrderCard`:** `{id, number, store: {id,name,city}, supplier: {id,name}, status, source, payment_status,
delivery_kind, total, currency, items_count, units, created_at, expected_at}`.
**`Order`:** card + `items: OrderItem[]`, `comment`, `timeline: OrderEvent[]`.
**`source`:** `cabinet` when the store sent the draft from its panel, `api` when the open API created it; the
supplier's «Продажи» page splits its queue by this field.
**`Draft`:** `{id, number, status, comment, delivery_kind, items: DraftItem[], groups: [{supplier, subtotal}],
total, units}`.
**Statuses:** canonical `draft|sent|processing|packed|shipped|delivered|cancelled`. The frontend maps them to
role labels. A client sending an old label is a 422.
**Price authority:** the server ignores a client `unit_price`; if a draft item's listing price changed, send
returns `409 price_changed` with the new price and item. The frontend must remove the editable price or turn it
into a negotiation request (GB-D4).

## 6. Sales

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/v1/sales` | `?channel=&period=7|30|0&q=&cursor=&limit=` | `{items: Sale[], next_cursor, totals}` |
| GET | `/v1/sales/{id}` | — | `Sale` |
| PATCH | `/v1/sales/{id}/status` | `{status, reason?}` | `Sale` (refund needs a reason) |
| DELETE | `/v1/sales/{id}` | — | 204 |
| POST | `/v1/sales/bulk/delete` | `{ids: UUID[]}` | `{deleted}` |
| POST | `/v1/sales/bulk/status` | `{ids: UUID[], status, reason?}` | `{updated}` |

**`Sale`:** `{id, number, at, channel, customer, status, items: [{sku,name,quantity,price,cost}],
total, cost, margin, bot_username?, manager?}`. Only the store account (or the operator) reads its sales.
Ingestion is in the open API (§17).

## 6.1 Store assortment — «Мои товары»

The store's own catalogue: the goods it bought on the platform, the goods it added by hand, their stock and
the retail price it sells at. A bought product is built from the store's delivered orders minus its paid sales;
a manual item starts from its own stock. Only the store account reads or changes its assortment.

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/v1/store/products` | `?q=&stock=all|in|out|negative&cursor=&limit=` | `{items: StoreProduct[], next_cursor, totals}` |
| POST | `/v1/store/products` | `{sku, name, supplier_name?, purchase_price?, retail_price?, stock}` | `StoreProduct` (201) |
| PUT | `/v1/store/products/purchases/{product_id}` | `{retail_price?, stock_adjustment}` | 204 |
| DELETE | `/v1/store/products/purchases/{product_id}` | — | 204 (hides a bought product; order history stays) |
| PATCH | `/v1/store/products/{id}` | `{name?, sku?, supplier_name?, purchase_price?, retail_price?, stock_adjustment?}` | 204 |
| DELETE | `/v1/store/products/{id}` | — | 204 |
| POST | `/v1/store/products/bulk` | `{targets, ...fields}` | `{updated}` |
| POST | `/v1/store/products/bulk/delete` | `{targets}` | `{deleted}` |

**`StoreProduct`:** `{id?, product_id?, sku, name, supplier_name, purchase_price?, retail_price?,
purchased, sold, stock_adjustment, stock, source: purchase|manual, updated_at?}`.
**Stock:** `stock = purchased − sold + stock_adjustment` for a bought product; `stock = stock_adjustment − sold`
for a manual item. A paid sale matches by SKU; a sale without a SKU changes no stock.
**Permission:** the `orders` permission; the endpoint resolves the store from `X-Portal-Role`.

## 7. Messaging

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/v1/conversations` | `?q=&cursor=&limit=` | `{items: Conversation[], next_cursor}` |
| GET | `/v1/conversations/{id}` | — | `Conversation` |
| POST | `/v1/conversations` | `{counterpart_account_id}` or `{supplier_id}` | `Conversation` |
| GET | `/v1/conversations/{id}/messages` | `?after_seq=&before_seq=&limit=` | `{items: Message[], next_cursor}` |
| POST | `/v1/conversations/{id}/messages` | `{client_id, kind, body, reply_to?, attachments?}` | `Message` (201) |
| PATCH | `/v1/conversations/{id}/messages/{message_id}` | `{text}` | `Message` (edit, ≤ 1 h) |
| DELETE | `/v1/conversations/{id}/messages/{message_id}` | — | 204 (soft delete; own message) |
| POST | `/v1/conversations/{id}/messages/delete` | `{ids, for_everyone?}` | 204 (batch); own messages from both sides unless `for_everyone` is false, foreign ones only from the account's view (ADR 0113) |
| POST | `/v1/conversations/{id}/messages/{message_id}/react` | `{emoji}` | `Message` |
| POST | `/v1/conversations/{id}/messages/{message_id}/pin` | — | `Conversation` |
| POST | `/v1/conversations/{id}/read` | `{seq}` | 204 |
| POST | `/v1/conversations/{id}/block` | — | `Conversation` |
| DELETE | `/v1/conversations/{id}/block` | — | `Conversation` |
| PATCH | `/v1/conversations/{id}` | `{pinned?, hidden?}` | `Conversation` |
| POST | `/v1/ws/tickets` | `{purpose: "messaging"}` | `{ticket, expires_in}` |

**`Conversation`:** `{id, kind, counterpart: {account_id, name, phone?, online, unread, pinned, blocked},
last_message, pinned_message_id?}`.
**`Message`:** `{id, seq, from_me, sender: {account_id, user_id, name}, at, kind, body, read, reply_to?,
forwarded_from?, edited_at?, reactions?, my_reaction?, attachments?}`.
**Rules:** message body ≤ 10 000 chars for text; attachments through `/v1/me/uploads`; a blocked conversation
rejects sends with 403 `conversation_blocked`; a support conversation is created by the support flow.

## 8. Files

Existing Gorbusha routes, account-scoped. The shapes stay compatible where the frontend uses them.

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/v1/files` | `?folder_id=&view=&q=&cursor=` | `{items: FileItem[], next_cursor}` |
| POST | `/v1/files` | upload ids + folder + leo flag | `{items: FileItem[]}` |
| GET | `/v1/files/folders` | — | `{items: Folder[]}` |
| POST | `/v1/files/folders` | `{name}` | `Folder` |
| PATCH/DELETE | `/v1/files/folders/{id}` | `{name?, leo?}` | `Folder` / 204 |
| PATCH | `/v1/files/{id}` | `{name?, folder_id?, leo?, starred?}` | `FileItem` |
| DELETE | `/v1/files/{id}` | — | 204 (soft/undo window) |
| POST | `/v1/files/{id}/copy` | `{name}` | `FileItem` |
| GET | `/v1/files/{id}/download` | — | signed URL / stream |
| GET | `/v1/files/storage` | — | `{used_bytes, limit_bytes, leo_used_bytes, leo_limit_bytes}` |
| POST | `/v1/me/uploads` | `{filename, size, content_type, purpose}` | `{upload_id, part_urls, expires_in}` |
| POST | `/v1/me/uploads/{id}/complete` | `{parts}` | `{file_id}` |
| DELETE | `/v1/me/uploads/{id}` | — | 204 |

**Changes from Gorbusha:** `account_id` is implicit; workspace sharing and knowledge quota are removed;
`purpose` is added (`price_list`, `message_attachment`, `support_attachment`, `mail_attachment`,
`task_attachment`, `avatar`, `meeting_recording`, `export`).

## 9. Tasks and boards

Existing routes, account-scoped:

`GET/POST /v1/boards`, `GET/PATCH/DELETE /v1/boards/{id}`, `PUT /v1/boards/{id}/layout`,
`POST /v1/boards/{id}/cards`, `PATCH /v1/boards/{id}/cards/{task_id}`,
`GET/POST /v1/boards/{id}/columns`, `PATCH/DELETE /v1/boards/{id}/columns/{column_id}`,
`PUT /v1/boards/incoming`, `GET/POST /v1/tasks`, `GET/PATCH/DELETE /v1/tasks/{id}`,
`POST /v1/tasks/delete`, `GET /v1/tasks/today`, subtasks/comments/attachments/stickers/clocks as in the
existing contract.

**Changes:** a board belongs to an account and is visible to members with `cabinet`; the personal/incoming
board remains personal per user; workspace projects and meeting action-item projections are removed unless
notes action items are kept. Jira routes are kept only if the Jira connector is enabled (GB-D7).

## 10. Meetings and notes

Existing routes, account-scoped:

`GET/POST /v1/meetings/rooms`, `GET/PATCH /v1/meetings/rooms/{id}`, `POST /v1/meetings/rooms/{id}/end`,
`POST /v1/meetings/join/{token}`, `GET/POST /v1/meetings/rooms/{id}/chat`,
`PUT /v1/meetings/rooms/{id}/board`, recording routes, `POST /v1/livekit/webhook`,
`POST /v1/meetings/passes/refresh`, broadcasts.

Notes: `GET /v1/notes`, `GET /v1/notes/{id}`, `PUT …/my-notes`, `GET …/write-up`, `GET …/transcript`,
`GET …/findings`, share-link routes, `POST /v1/me/sessions/{id}/end`, `GET /v1/me/runs/{id}`.

**Changes:** rooms belong to an account; store paths use the same API; no native-only capture routes;
notes are reachable from the meeting page (restore the frontend route or remove the link).

## 11. Calendar

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/v1/calendar/events` | `?from=&to=&calendars=` | `{items: CalendarEvent[]}` |
| POST | `/v1/calendar/events` | event | `CalendarEvent` |
| GET | `/v1/calendar/events/{id}` | — | `CalendarEvent` |
| PATCH | `/v1/calendar/events/{id}` | fields | `CalendarEvent` |
| DELETE | `/v1/calendar/events/{id}` | — | 204 |
| POST | `/v1/calendar/events/{id}/move` | `{start, end}` | `CalendarEvent` |

**`CalendarEvent`:** `{id, calendar_id, title, description?, start, end, all_day, recurrence?, location?,
join_url?, attendees: [{name, email?}], created_by, updated_at}`.
External calendars are optional; if enabled, `GET /v1/calendar/calendars` lists them and a sync status is
reported. The UI reads events for a window, not the whole history.

## 12. Mail

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/v1/mail/accounts` | — | `{items: MailAccount[]}` |
| GET | `/v1/mail/messages` | `?account_id=&folder=&q=&label=&cursor=&limit=` | `{items: Mail[], next_cursor, counts}` |
| GET | `/v1/mail/messages/{id}` | — | `Mail` (marks read) |
| PATCH | `/v1/mail/messages/{id}` | `{is_read?, is_pinned?, is_priority?, folder?, labels?}` | `Mail` |
| POST | `/v1/mail/messages/{id}/reply` | `{body, attachments?}` | `Mail` (202) |
| POST | `/v1/mail/drafts` | `{to, cc?, subject, body, attachments?}` | `Mail` |
| PATCH/DELETE | `/v1/mail/drafts/{id}` | fields | `Mail` / 204 |
| POST | `/v1/mail/messages/archive` | `{ids}` | 204 |
| GET | `/v1/mail/insights` | — | `MailInsightsResponse` |

**Open:** mailbox provisioning/connection (GB-D11). The contract above assumes a mailbox exists. If Gorbusha
only connects existing mailboxes, `POST /v1/mail/accounts` starts an OAuth/IMAP flow and `DELETE` disconnects.

## 13. Support

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/v1/support/tickets` | `?status=&cursor=` | `{items: Ticket[], next_cursor}` |
| POST | `/v1/support/tickets` | multipart `subject, category, body, files` | `TicketDetail` (201) |
| GET | `/v1/support/tickets/{id}` | — | `TicketDetail` (marks read) |
| POST | `/v1/support/tickets/{id}/messages` | multipart `body, files` | `TicketDetail` |
| PATCH | `/v1/support/tickets/{id}` | `{status?, rating?, unread?}` | `TicketDetail` |
| GET | `/v1/admin/support/conversations` | `?status=&assignee=&priority=&q=` | `{items: Conversation[], counts}` |
| GET | `/v1/admin/support/conversations/{id}` | — | `TicketDetail + internal_notes` |
| PATCH | `/v1/admin/support/conversations/{id}` | `{status?, assignee?, priority?}` | `Conversation` |
| POST | `/v1/admin/support/conversations/{id}/messages` | `{body, internal?: bool, files?}` | `TicketDetail` |
| GET | `/v1/admin/support/canned-replies` | — | `{items: CannedReply[]}` |

**Ticket statuses:** `open|awaiting_you|resolved`; **author:** `you|support|system`; **system events:**
`acknowledged|resolved|reopened`. Attachments: ≤ 5 per message, ≤ 10 MB each. Rating: `good|bad` once after
resolution.

## 14. Billing

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/v1/billing/plans` | — | `PlansResponse {plans, current_plan_id, seat, effective_plan_id, usage}` |
| POST | `/v1/billing/checkout` | `{plan_id, seats?}` | `{url}` |
| POST | `/v1/billing/sales-inquiry` | `{work_email, company, team_size, message}` | 202 `{status: "received"}` |
| GET | `/v1/settings/billing` | — | `{plan, renews_at, payment_methods, invoices}` |
| POST | `/v1/settings/billing/portal` | `{intent, payment_method_id?}` | `{url}` |
| GET | `/v1/settings/usage` | — | `Usage` |
| GET | `/v1/admin/billing/overview` | `?period=` | KPIs, revenue series, statuses, payouts |
| GET | `/v1/admin/billing/transactions` | `?q=&status=&cursor=` | `{items: Transaction[], next_cursor}` |
| GET | `/v1/admin/billing/transactions/{id}/invoice` | — | PDF/HTML |
| POST | `/v1/admin/billing/transactions/{id}/refund` | `{amount_cents?, reason?}` | `Refund` |

**Plan catalogue:** one Gorbusha catalogue (GB-D8). The store's plan id is the same id as the billing plan.
The `entitlements` shape is reduced to the limits the product enforces; unknown fields are additive.

## 15. Analytics

| Method | Path | Query | Response |
|---|---|---|---|
| GET | `/v1/analytics/dashboard` | `?period=day|week|month|year&employees=&departments=&directions=` | `SupplierDashboard` |
| GET | `/v1/analytics/store` | `?period=7|30|90|all` | `StoreDashboard` |
| GET | `/v1/admin/analytics/ecosystem` | `?period=7d|30d|90d|all` | `EcosystemDashboard` |

**`SupplierDashboard`:** `period`, `points[{day, amount}]`, `total`, `previous`, `delta`,
`average_per_day`, `average_order`, `orders`, `margin`, `catalogue{products, out_of_stock, fresh_at}`,
`statuses[{key, count, amount}]`, `top_stores[{id, name, orders, amount}]`,
`top_categories[{key, amount}]`, `top_products[{id, name, sku, quantity, amount}]` and
`dimensions: null` until the owner defines an employee/department/direction source (GB-D10).
**`StoreDashboard`:** `period`, `points[{day, amount}]`, `total`, `previous`, `delta`,
`active_orders`, `shipped_orders`, `draft_orders`, `suppliers`, `average_order`, `out_of_stock`,
`top_suppliers`, `categories[{key, count}]`, `recent[{id, number, supplier, amount, status,
created_at}]`, `attention{drafts, shipped, out_of_stock}`. **`EcosystemDashboard`:** `stores`,
`suppliers`, one `orders` funnel (the two old cards were the same orders), `catalog`, `top_stores`,
`top_suppliers`, `attention`, `recent`; it is read behind the admin session. Money fields are
decimal strings; `day` is a business date in `BUSINESS_TIME_ZONE`; the supplier and store routes
read only the caller's projected rows, the ecosystem route reads the combined EU row.

## 16. Agent (Leo)

Existing contract, account-aware:

`GET/POST /v1/agent/threads`, `GET/PATCH/DELETE /v1/agent/threads/{id}`,
`GET /v1/agent/threads/{id}/messages`, `POST /v1/agent/threads/{id}/turns` (SSE),
`GET /v1/agent/runs/{id}/events`, `POST /v1/agent/runs/{id}/cancel`,
`GET /v1/agent/actions`, `POST /v1/agent/actions/{id}/approve|reject`,
`GET/PATCH /v1/agent/settings`, `GET/POST /v1/agent/skills*`, `GET /v1/agent/memory/*` (only if kept),
`/v1/admin/agent/*`.

**Account context:** a turn carries the active account and portal role; tools read/write only that account.
**Tools:** catalog, orders, messaging, accounts, analytics, files, tasks, meetings, notes, mail, support.
**Writes** go through the Action Gateway with a preview and one execution per item key.

## 17. Open API and webhooks

### 17.1 Authentication and scopes

`Authorization: Bearer sk_live_<kind>_<random>`. Test (`sk_test_…`) keys are not issued until a
real sandbox exists: a test key would otherwise read and change live account data. Scopes:

| Scope | Allows |
|---|---|
| `catalog:read` | market/catalog products, best prices, offers |
| `prices:read` / `prices:write` | supplier: read its own purchase prices / update a purchase price by SKU |
| `stock:read` / `stock:write` | stock / update stock |
| `orders:read` / `orders:write` | orders / create and move |
| `suppliers:read` | supplier directory (store) |
| `stores:read` | client stores (supplier) |
| `sales:read` / `sales:write` | store sales (new; GB-D5) |

Webhook endpoints, deliveries and the Telegram bot are managed from the cabinet with the
`team` permission; an API key cannot manage the account's integrations.

A scope outside the account kind is rejected at key creation (422 `scope_not_allowed`). Rate limits: 60, 300,
600, 3000/min; over limit 429 `rate_limited` + `Retry-After`.

### 17.2 Routes

| Method | Path | Scope | Body / query |
|---|---|---|---|
| GET | `/v1/open/catalog/products` | `catalog:read` | `?query=&supplier_id=&category=&limit=&cursor=` |
| GET | `/v1/open/catalog/stock` | `stock:read` | `?sku=A,B` |
| GET | `/v1/open/prices` | `prices:read` | `?cursor=&limit=` (supplier only) |
| PUT | `/v1/open/prices/{sku}` | `prices:write` | `{price}` |
| PUT | `/v1/open/stock/{sku}` | `stock:write` | `{stock}` |
| GET | `/v1/open/orders` | `orders:read` | `?status=&since=&limit=&cursor=` |
| POST | `/v1/open/orders` | `orders:write` | `{supplier_id, items: [{sku, quantity}], comment?, delivery_kind?}`; `Idempotency-Key` |
| PATCH | `/v1/open/orders/{id}` | `orders:write` | `{status}` |
| GET | `/v1/open/suppliers` | `suppliers:read` | `?cursor=&limit=` |
| GET | `/v1/open/stores` | `stores:read` | `?cursor=&limit=` |
| GET | `/v1/open/sales` | `sales:read` | `?since=&cursor=&limit=` |
| POST | `/v1/open/sales` | `sales:write` | `{external_id, at, channel, customer, items, status}`; `Idempotency-Key` |

**Responses:** the same shapes as the cabinet but the minimal external projection (no markup, no internal
ids except public ids). `next_cursor` everywhere. Create order 201, status 200, invalid state 409.

### 17.3 Webhook payloads

Headers: `X-Gorbusha-Event`, `X-Gorbusha-Delivery`, `X-Gorbusha-Signature: t=<unix>,v1=<hex>`,
`Content-Type: application/json`. The signature is `HMAC-SHA256(secret, "<t>.<body>")`; the receiver should
reject a timestamp older than 5 minutes.

Events: `catalog.price_changed` `{supplier_id, sku, price, old_price, at}`;
`catalog.stock_changed` `{supplier_id, sku, stock, at}`;
`price_list.updated` `{supplier_id, price_list_id, status, items_count, at}`;
`order.created` `{order_id, number, store_id, supplier_id, total, currency, at}`;
`order.status_changed` `{order_id, number, status, previous_status, at}`;
`sale.recorded` `{sale_id, number, store_id, channel, total, status, at}` (if GB-D5 confirms).

Delivery: 2xx success; other answers retry with 5 s doubling to 120 s, max 3 attempts; every attempt is in
`/v1/api-access/{account}/webhooks/{id}/deliveries`.

### 17.4 Telegram

`GET/PUT/PATCH/DELETE /v1/api-access/{account}/telegram`.

`PUT` `{bot_token, chat_id, events, mode}`; the server checks `getMe`, stores the encrypted token and a secret
prefix, and registers the webhook at `/v1/telegram/webhook/{account}`. `PATCH` `{paused}`. The bot commands
are documented in the operational runbook; the open API is the contract, the bot is a channel.

## 18. WebSocket

`WS /v1/ws/messaging` — see [03-ARCHITECTURE.md](03-ARCHITECTURE.md) §8.4.

- Max frame 64 KB; text/JSON only; binary attachments go through the upload flow, not the socket.
- Auth: ticket from `POST /v1/ws/tickets` (60 s TTL, one use), then `hello`.
- Subscribe to conversations the account may read; the server rejects a foreign conversation.
- Heartbeat `ping`/`pong` every 25 s; a silent socket is closed after 60 s.
- On reconnect, the client asks REST for messages after the last `seq` and then subscribes.
- Call signalling is relayed to the conversation: `call.invite`, `call.answer`, `call.ice`,
  `call.decline`, `call.end`. These frames are ephemeral, are not stored, and never carry
  media; WebRTC media is DTLS-SRTP encrypted between the two devices.

## 19. Coded errors

Codes are snake_case; the frontend words them in its i18n catalogues. The full list is owned by the slices;
the shared ones:

| Code | HTTP | Meaning |
|---|---|---|
| `invalid_request` | 400 | Malformed body/query |
| `unauthorized` | 401 | No/invalid token |
| `token_expired` | 401 | Refresh required |
| `forbidden` | 403 | Role/permission denied |
| `scope_denied` | 403 | API key lacks the scope |
| `not_found` | 404 | Absent or unreadable |
| `account_not_found` | 404 | Foreign/unknown account |
| `conflict` | 409 | Generic state conflict |
| `order_status_changed` | 409 | Expected status no longer current |
| `price_changed` | 409 | Listing price differs at send |
| `stock_unavailable` | 409 | Not enough stock to reserve |
| `conversation_blocked` | 403 | Blocked counterpart |
| `rate_limited` | 429 | Rate limit; `Retry-After` |
| `validation_error` | 422 | Field-level validation; `loc`/`type`, never input values |
| `home_unavailable` | 503 | The account's home is unreachable |
| `storage_unavailable` | 503 | The home's bucket is unreachable |
| `video_unavailable` | 503 | LiveKit unreachable |
| `agent_unavailable` | 503 | AI provider/agent unavailable |
| `import_failed` | 422 | Unsupported/corrupt price list (also stored on the list) |
| `plan_limit_reached` | 402 | Entitlement exhausted |

A `detail` field is kept only for a native-compatible route; new routes use the code and structured params.
