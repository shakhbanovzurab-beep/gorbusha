# Gorbusha decision register

- **Status:** proposed decisions from the audit. The owner confirms or changes each one. Items marked
  **blocker** must be settled before the package that depends on them starts.
- **Rule:** a decision that changes architecture is recorded as an ADR. The five largest are ADR 0076–0080;
  this register holds the working details, alternatives and open questions.

## Settled by evidence (no decision needed)

| ID | Fact | Evidence |
|---|---|---|
| E1 | The frontend is the functional source; Gorbusha is a reference, not a specification. | User instruction; `.claude/CLAUDE.md` |
| E2 | Feature-first vertical slices + Clean Architecture inside each slice + explicit contracts are mandatory. | `.claude/CLAUDE.md`; `backend/README.md` |
| E3 | The backend keeps the Gorbusha `core/` infrastructure (home-aware DB, Valkey, S3, outbox, TaskIQ, idempotency, pagination, error envelope, access policy, RLS, observability). | `02-SHOSAI_RECONCILIATION.md` §5 |
| E4 | Supplier and store are two company accounts, not two workspaces of a person; the frontend guards by portal role. | `features/identity/domain/portal-role.ts`, `/app` and `/store` routes |
| E5 | The supplier imports upstream vendor price lists and sells to stores; the store buys from platform suppliers. | `features/prices`, `features/store-catalog`, `features/store-orders` |
| E6 | The store market must not expose purchase prices or markup. | Domain separation; `MarketRow` target |
| E7 | A draft may contain several suppliers and splits into one order per supplier. | `features/store-orders/model/store.ts` `splitDraft` |
| E8 | Messaging is 1:1 account conversations, not Gorbusha team chats. | `features/messenger` (one API-backed store since G4) |
| E9 | API access is account-scoped and external; it is a public contract. | `features/api-access`, `frontend/docs/api-access-api.md` |
| E10 | The supplier dashboard's employee/department/direction revenue has no source of truth in the frontend. | `features/products/model/revenue-demo.ts`; no creation flow |
| E11 | The admin dashboard's two order flows are the same orders seen from two sides. | `features/admin-dashboard/model/ecosystem.ts`, both demo datasets |
| E12 | No routed screen needs Gorbusha workspaces/hubs/knowledge/memory/proactive/mcp/releases/telemetry. | `app/routes/*`; `01-FUNCTIONAL_MAP.md` §2.2 |

## GB-D1 — Package and product identity

**Status:** proposed, **blocker** for G0.

**Question:** keep the Python package and product names `shosai`, or rename to `gorbusha`?

**Recommendation:** rename the code and product now: package `gorbusha`, project name, CLI, image, user-facing
and model-facing text, docs titles, OpenAPI title and generated clients. Keep HTTP paths and cookie semantics.
**Keep the operational identifiers** — `shosai_*` metrics, `shosai:` Valkey namespace, `shosai_admin`/
`shosai_connect` cookies, database roles/names, bucket names and registry image tags — until a dedicated cutover
runbook can move them without invalidating live metrics, keys, grants and buckets. Configuration variable names
have no product prefix and are unchanged. Rename those at cutover, not by a blind replacement.

**Why:** every later file, table comment and ADR would otherwise carry a foreign product name; the frontend
already says Gorbusha; there are no external Python consumers to keep a compatibility alias for. The code rename
is mechanical and testable; the infrastructure rename needs a migration, not a search-and-replace.

**Alternatives:** keep `shosai` forever (confusing, contradictory docs); keep a `shosai` compatibility package
that re-exports `gorbusha` (adds a second import path and hides mistakes); rename only the docs (worse); rename
everything at once (breaks live metrics, keys, grants and buckets in one step).

**Consequences:** a large but mechanical diff across imports, tests, Docker, README and docs; the operational
identifiers stay `shosai` for G0 and are renamed at cutover. No API/URL change.

**Update 2026-12-10:** the owner decided to rename the operational identifiers now, not at a later cutover —
[ADR 0093](../adr/0093-gorbusha-operational-identifiers.md).

**Frontend changes:** none (internal names only).

## GB-D2 — Tenancy: accounts instead of workspaces

**Status:** proposed, **blocker** for G0.

**Question:** keep Gorbusha's person + workspace + per-resource grants, or adopt person + account memberships
with job-title permissions?

**Recommendation:** **account tenancy**:
- A supplier or a store is an `account` with a home, status, plan and company profile.
- A person joins accounts through `memberships` with a job title (`head|buyer|analyst|assistant`) and derived
  permissions (`cabinet|prices|orders|billing|team`).
- All account resources are visible to members with the relevant permission; there is **no per-resource
  sharing**, no access levels, no `resource_grants`, no projects/teams.
- Keep the Gorbusha access-policy *shape* (`readable`, `filter_readable`, `require(permission)`) so slices keep
  their read predicates; the implementation is account-based.
- Rename `organizations` → `accounts`, `org_id` → `account_id`, drop the workspace tables.

**Why:** the frontend has no per-item sharing, no workspace screens, and no teams. Carrying the workspace model
would add tables, joins and UI concepts with no consumer, against the "no capability without a consumer" rule.
Job titles are the only permission model the UI shows.

**Alternatives:** keep workspaces internally with `access=organization` (lower migration risk, but dead
complexity and confusing names); per-resource grants (not requested); person-only tenancy (cannot represent a
company team).

**Consequences:** every retained slice's scope changes; RLS policies and `account_data` change; a person may
belong to several accounts of their home; the active account is resolved from the portal role and optional
`X-Account-ID`; a future account switcher is a frontend change.

**Frontend changes:** team settings use the API; permission-aware navigation; account switcher only if a person
has several accounts of one kind (not in the current UI).

**Blocking package:** G0.

## GB-D3 — Catalogue, vendors and the store market

**Status:** proposed, **blocker** for G1.

**Question:** what does a supplier own, what does a store see, and what is the price?

**Recommendation:**
- A supplier account owns upstream **vendors**, price lists, canonical products, offers, markup rules,
  overrides and **listings**.
- A canonical product is keyed by `brand|normalize(name)` inside the supplier account; every offer is kept.
- The supplier's catalogue shows purchase prices, markup, sale prices and margin.
- A **listing** is the supplier's best offer for a product plus its markup: the sale price, stock, SKU,
  category, supplier profile. Only listings are visible to stores.
- The store market reads listings; purchase price and markup are never selected.
- The category classifier is a backend domain function; the frontend copy is removed when the API lands.

**Why:** the current demo lets the store read `CatalogOffer.price` (the purchase price) and shows the same
suppliers in both panels. That is demo scaffolding; a production marketplace must protect margin and isolate
supplier cost data. The target is the only coherent commercial model for the screens.

**Alternatives:** stores see purchase prices and negotiate (destroys the supplier's margin, not requested);
one global products table without supplier isolation (leaks cost data); a separate "published products" table
with a manual publish step (no UI for it).

**Consequences:** a listing projection and recompute task; a migration from demo offers; the store market
contract uses sale price; the supplier's "best purchase" and "sale price" remain separate fields.

**Frontend changes:** `features/store-catalog` reads the market API; no UI change beyond the data source and
the target `MarketRow` mapping. `features/products` reads the supplier API.

**Blocking package:** G1.

## GB-D4 — Order lifecycle, price authority, reservations

**Status:** proposed, **blocker** for G2.

**Question:** one order store or two; who owns the price; when is stock reserved; who may cancel?

**Recommendation:**
- **One order store** with canonical statuses `draft|sent|processing|packed|shipped|delivered|cancelled`, and
  two role projections (supplier/store labels). The `commerce` and `store-orders` frontend enums map to it.
- A draft may contain many suppliers; send is atomic, validates listings and creates one order per supplier.
- **The listing price is authoritative.** A client cannot submit an arbitrary unit price; a changed price is
  `409 price_changed` with the current price. Remove the draft's editable price or turn it into a negotiation
  request (which needs a separate flow and approval; not in the current UI).
- **Reserve stock on send**, release on cancellation, consume on delivery. Stock from an import overwrites the
  available quantity but never silently drops reservations.
- Supplier: `sent→processing→packed→shipped→delivered`; store: `shipped→delivered` (receive). Cancel: supplier
  before delivered; store before shipped. Confirm the store's cancellation point.
- One order number sequence per home; both sides see the same number.

**Why:** two frontend models would mean two truths and incompatible transitions. Client-set prices are a
business/security hole. Reservations are the only way to avoid overselling when two stores buy the last item.

**Alternatives:** two order stores (duplicate status/labels, reconciliation); client price (unsafe); no
reservations (oversell); reserve on confirm only (a sent order can oversell while the supplier decides).

**Consequences:** migrations; order events; a reservation expiry job; frontend status enum unification; the
draft editor's price input changes.

**Frontend changes:** `features/commerce` and `features/store-orders` use one API; status mapping; handle
`price_changed`/`stock_unavailable`; remove/relabel the editable price.

**Blocking package:** G2.

## GB-D5 — Sales ingestion

**Status:** proposed, **blocker** for G3.

**Question:** where do store sales come from, and what scopes/endpoints expose them?

**Recommendation:** sales are recorded through the **open API** (`POST /v1/open/sales`, scopes
`sales:read|write`) and the **Telegram bot**; deduplicate by `(store_account_id, external_id)` and
`Idempotency-Key`. The store panel reads `/v1/sales`. There is no manual sales form; if the owner wants one, it
is a separate frontend feature.

**Why:** the frontend names four channels (Telegram bot, site, retail, API) and offers no creation form. The
open API and bot are already in the product. Inventing a sales form would add a UI nobody asked for; leaving
the screen demo-only would be a lie.

**Alternatives:** derive sales from purchase orders (wrong: purchases are not consumer sales); add a manual
form (new UI, not in the frontend); exclude the sales screen (it is routed and in the nav).

**Consequences:** new scopes and open endpoints; bot command; idempotency; sales partitions/retention; the
sales screen becomes truthful. Retail sales are only possible through the API/CRM or a future manual form.

**Frontend changes:** `features/store-sales` reads the API; the bot banner points to Settings › API.

**Blocking package:** G3.

## GB-D6 — API access: scopes, permission, webhook headers

**Status:** proposed, **blocker** for G5.

**Question:** who may manage keys; which scopes exist; what are the external headers/limits?

**Recommendation:**
- Scopes: `catalog:read`, `prices:read|write`, `stock:read|write`, `orders:read|write`, `suppliers:read`
  (store), `stores:read` (supplier), `sales:read|write`. Webhook and Telegram management stays in the
  cabinet behind the `team` permission; no key can change the account's integrations.
- Key/webhook/Telegram management requires the `team` permission (recommended: head only). A buyer/analyst must
  not issue a full-access key.
- Keys are high-entropy, hashed, prefix-listed, shown once; rate limits 60/300/600/3000 per minute; logs 90 days.
- Webhook headers are `X-Gorbusha-Event`, `X-Gorbusha-Delivery`, `X-Gorbusha-Signature` (not `X-Gorbusha-*`);
  signature `HMAC-SHA256(secret, "<t>.<body>")`; SSRF guard; three attempts.
- The account in `/v1/api-access/{account}` is a check, resolved from the session; never a grant.

**Why:** the current UI exposes keys to any member and the docs use the Gorbusha name. Renaming now avoids a
public rename later. Limiting key management protects the account.

**Alternatives:** any member can manage keys (risk); keep `X-Gorbusha-*` (brand mismatch, no consumers yet);
unlimited scopes (violates least privilege).

**Consequences:** API contract and frontend docs change; permission-aware API settings; logs retention and
partitioning.

**Frontend changes:** API settings section gated by permission; real endpoints; docs updated.

**Blocking package:** G5.

## GB-D7 — Retained collaboration scope

**Status:** accepted in part, G8: notes route restored; account boards and rooms remain.

**Question:** which collaboration features remain, and what happens to the notes route?

**Recommendation:** keep `files`, `tasks/kanban`, `meetings`, `notes` (recordings only), `calendar`, `mail`,
`agent` (Leo), `studio` (models only), `billing`. Exclude `hubs`, `knowledge`, `commitments`, `proactive`,
`errands`, `mcp`, `chats`, `releases`, `telemetry`, `capture`, `memory` UI, `decisions` product surface,
`site`.
- Notes: restore `/app/notes/:id` (and the library if the owner wants) or remove the meeting links; keep the
  recordings backend for the meetings screen. Recommendation: restore the detail route, not the full Gorbusha
  library.
- Kanban: account boards; Jira only if the owner confirms it; otherwise remove the Jira dialog.
- Meetings: keep the web room features the frontend shows (chat, reactions, hands, recording, board,
  broadcasts); remove desktop/native capture.
- File manager: keep storage quota and "use with Leo"; drop knowledge quota and workspace sharing.
- Mail: see GB-D11.

**Why:** every excluded slice has no routed screen; keeping it costs code, migrations and tests. Notes is the
only partly consumed orphan and must be fixed either way.

**Alternatives:** keep everything "just in case" (violates no-capability-without-consumer); remove notes
entirely (the meetings screen loses recordings and has dead links until the frontend changes).

**Consequences:** delete/omit code; smaller surface; the frontend cleanup in G9.

**Frontend changes:** notes route or link removal; kanban Jira removal if not confirmed; file manager cleanup.

**Blocking package:** G8.

## GB-D8 — Plan catalogue and entitlements

**Status:** proposed, **blocker** for G8.

**Question:** which plans does Gorbusha sell, and what do they unlock?

**Recommendation:** one catalogue with Gorbusha names. The store's `Старт|Рост|Бизнес|Про` become the plan
slugs/names; the supplier uses the same catalogue or a supplier audience. Minimum entitlements enforced by
screens: `file_manager_gb`, `meeting_minutes_per_month`, `room_participants`; add `team_members`,
`api_access`, `price_lists`, `catalog_products`, `support_priority` as limits become enforceable. Remove
`knowledge_base_mb` and frontier-token limits unless Leo billing needs them. The upgrade page reads the same
catalogue; the store profile's plan id is the billing plan id.

**Why:** the current store plan enum cannot be looked up in the billing catalogue, and the upgrade page shows
Gorbusha plans. One catalogue removes the contradiction.

**Alternatives:** keep Gorbusha plans (wrong names/limits); keep two catalogues (the store plan is decorative,
the upgrade page sells something else); no plans (no monetization).

**Consequences:** billing migration/seed; entitlement checks in catalog/files/meetings/API; the frontend store
model reads the plan from the account API; upgrade wording.

**Frontend changes:** store plan display from the API; upgrade plan names; plan gates.

**Blocking package:** G8.

## GB-D9 — Account onboarding and moderation

**Status:** decided by the owner on 2026-12-11 ([ADR 0095](../adr/0095-accounts-opened-by-the-admin.md)):
the admin opens every supplier and store account with an email login and a password (a store active or
awaiting its cash payment, [ADR 0123](../adr/0123-stores-pay-in-cash-and-access-follows-the-account.md)), and assigns a new password when one is forgotten. There is no self-service
registration, no email code and no social sign-in, now or as a later phase; every sign-in passes Turnstile.
The proposal below is kept as history.

**Question:** how does a supplier or store get an account, and how does the operator approve/pause it?

**Recommendation:**
- **Phase 1:** operator-created accounts and e-mail invitations (admin endpoint + a minimal admin screen);
  no public registration. A person accepts an invitation, sets a password and joins the account.
- **Phase 2 (next):** self-service registration with plan purchase, e-mail verification and moderation.
- Account statuses `pending|active|paused|frozen`; operator actions `approve`, `pause`, `resume`, `block`,
  `unblock`, each audited.
- Blocking is account-level; the person's other account is unaffected. The admin screen lists accounts (not
  only people) and filters by kind/status.

**Why:** the frontend has no registration route and no admin create/approve action, but a production
marketplace cannot run on seeded accounts. Operator onboarding is the smallest truthful flow and matches the
existing admin panel. Public registration is a product/growth decision with legal and plan implications.

**Alternatives:** public self-service now (needs a registration UI, captcha, e-mail, moderation, plan
selection); invite-only (no growth); seeded accounts (not production).

**Consequences:** admin account endpoints/screen; invitation acceptance; status enforcement; audit; onboarding
runbook. The admin users screen must change from person rows to account rows (or show both).

**Frontend changes:** admin accounts screen; invitation acceptance page; account status banners; block reasons.

**Blocking package:** G0 for invitations, G6 for admin accounts.

## GB-D10 — Dashboards, automation source, notifications

**Status:** accepted, implemented in G6; the automation half is G1 step 7.

**Question:** what do the dashboards show, what does automation update, and how are events notified?

**Recommendation:**
- **Supplier dashboard:** keep revenue, period and KPI, but use truthful dimensions: store, product/category,
  order status, and the team member who acted on an order. **Departments and "directions" require a new data
  source; do not invent them.** Either the owner defines them (e.g. account departments and product directions
  as first-class entities with UI) or the frontend adapts to the supported dimensions.
- **Admin dashboard:** one order funnel, not two; the two cards are the same orders. Collapse them.
- **Automation:** implement settings, manual run, recalculation and notifications for price changes/new
  vendors. "Auto-update price lists" needs a source (URL/API/file watcher); without it, do not schedule a
  no-op. Recommend a manual "re-parse the latest file" and an optional source URL as a later feature.
- **Notifications:** outbox events now; in-app/email/Telegram notifications in a later package (gr-17). The
  order/messaging/support events are the inputs. No notification UI exists today, so this is additive.

**Why:** the demo dashboard's dimensions and the auto-update switch have no data source; implementing them
would fabricate data. The admin duplication double-counts the same flow.

**Alternatives:** keep the demo dimensions (lies); add departments/directions entities and UI now (scope
explosion, not requested); schedule a no-op re-parse (misleading).

**Consequences:** analytics contract; frontend dashboard adaptation; automation scope; notification package.

**Frontend changes:** supplier breakdown widgets; admin duplicate cards; automation labels; notification
surfaces later.

**Blocking package:** G6; G1 step 7 for automation.

## GB-D11 — Mail, messenger links, external integrations

**Status:** accepted in part, G8: local calendar built; mail and messengers removed until a provider is confirmed.

**Question:** does Gorbusha own a mailbox/calendar, or connect the account's existing ones? Are Account ›
Messengers (Telegram/Slack) and Jira in scope?

**Recommendation:**
- **Mail:** connect the account's existing mailbox through `connectors` (start with one provider; IMAP/SMTP
  for Yandex/Mail.ru; Gmail/Outlook if the owner accepts the provider review). Do not build an own mail server.
  If the owner does not want a provider integration yet, remove the mail route/nav item and keep the contract
  for later; do not ship a demo mailbox.
- **Calendar:** local account calendars first; external two-way sync only after a provider is connected and
  the owner confirms the scope.
- **Account › Messengers:** the UI links Telegram/Slack for team-chat commands, but no chat screens are
  routed. Recommend removing the group from the Account settings until team chats are a confirmed product;
  alternatively keep only the Telegram link as the Leo-from-Telegram channel with a defined command set.
- **Jira:** keep only if the kanban Jira board is a confirmed requirement; otherwise remove the dialog and the
  connector path.
- **Mail/calendar/Jira** all depend on `connectors`; expose only used apps.

**Why:** provider integrations are expensive and legally sensitive; a demo mailbox is not production. The
current UI has no connect flow, so a provider decision is unavoidable.

**Alternatives:** own mailbox (ops burden, deliverability, abuse); no mail at all (remove a routed screen);
full provider set now (large scope).

**Consequences:** G8 scope; connectors/app registrations; frontend settings/nav changes if excluded; legal
review for provider data.

**Frontend changes:** mail connect flow or route removal; Account › Messengers removal; Jira dialog removal if
excluded.

**Blocking package:** G8.

## GB-D12 — Data homes for Gorbusha

**Status:** proposed, **blocker** for G0 topology.

**Question:** keep Gorbusha's RU/EU homes and EU compute plane, or simplify to one home/country?

**Recommendation:** keep the home-aware infrastructure (RU and EU PostgreSQL, a bucket per home, the EU compute
plane), because:
- the frontend exposes `Me.home` and cross-border consent;
- suppliers may be non-Russian and stores may be in the EU;
- the retained Gorbusha core already implements home routing, RLS and transfers; removing it is a large,
  risky simplification;
- AI providers are not reachable from Russia, so the compute plane stays in the EU.

At launch, the RU home is the default. The EU home is available for non-RU accounts. If the owner confirms
Gorbusha is Russia-only, keep the mechanism but deploy one home; do not delete the code in the first release.

**Why:** the mechanism is already built and the frontend depends on `home`; a single-home rewrite would touch
every slice and remove a capability that may be needed for cross-border suppliers.

**Alternatives:** single RU home (simpler ops, but loses the frontend contract and future EU accounts); single
EU home (data residency risk for Russian users); compute in Russia (AI unreachable).

**Consequences:** two databases and buckets, home routing in every request, transfer/deletion registry, 45 ms
RU DB latency from the plane. The capacity plan accounts for it.

**Frontend changes:** none (the mechanism is transparent); the `home`/consent UI stays.

**Blocking package:** G0.

## Decision summary

| ID | Decision | Status | Blocks |
|---|---|---|---|
| GB-D1 | Rename package/product to `gorbusha` | proposed | G0 |
| GB-D2 | Account tenancy, no workspaces/per-resource grants | proposed | G0 |
| GB-D3 | Supplier catalogue + sale-price listings | proposed | G1 |
| GB-D4 | One order store, price authority, reservations | proposed | G2 |
| GB-D5 | Sales via open API + Telegram | proposed | G3 |
| GB-D6 | API scopes, `team` permission, `X-Gorbusha-*` | accepted | G5 |
| GB-D7 | Retained collaboration scope, notes route | proposed | G8 |
| GB-D8 | One Gorbusha plan catalogue | proposed | G8 |
| GB-D9 | Operator onboarding first, self-service later | proposed | G0/G6 |
| GB-D10 | Truthful dashboard dimensions, automation source, notifications later | accepted | G1/G6 |
| GB-D11 | Mail/calendar providers, messenger links, Jira | proposed | G8 |
| GB-D12 | Keep RU/EU homes and EU compute plane | proposed | G0 |
