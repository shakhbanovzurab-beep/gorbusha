# LEO-operations — Leo as each role's operational assistant

- **Status:** package 1 done and released on 2026-12-14 (f54eb1dc); packages 2–4 done on 2026-12-15;
  package 5 todo.
- **Decisions:** [ADR 0098](../../adr/0098-leo-operational-assistant.md) (LO-D1–LO-D7).
- **Brief:** the owner's of 2026-12-14 — Leo as assistant, analyst and executor of the administrator,
  the supplier and the store, with the deepest access each role allows and real actions inside the
  platform.
- **Rules:** CLAUDE.md, the [Leo architecture](../../design/leo/ARCHITECTURE.md), the `agent-architecture`,
  `fastapi`, `python-doctor`, Vercel and `react-doctor` skills.

## 1. The brief against what exists

| Role | Requirement | Before | Gap closed by |
|---|---|---|---|
| All | Real actions, not imitations; tasks carried to their result | every write stopped on a card; "one change at a time" | package 1: LO-D1, the new policy |
| All | Know whom Leo works for | the side known to single tools only | package 1: LO-D3 |
| All | Respect roles and rights | tools check the account's side; the SQL tool wrote outside the gateway | package 1: LO-D4 |
| All | Messages, meetings, mail, calendar, Kanban, boards, files | toolsets exist; mail and messages unlabelled | package 1: LO-D2; package 3 adds messaging a new counterpart |
| Supplier | Every product, its characteristics and prices; analyse, edit, rename, delete | reads, markup settings, SQL console writes without a card | package 1: `catalog.change_rows`; package 3: product edits in batches |
| Supplier | Sales: deep analytics, manage the data | `analytics.*`, `orders.*` reads; no status moves | package 1: LO-D5; package 3: a store's history with the supplier |
| Supplier | Stores: know and analyse them, write to them | `stores.list`; send only into an existing conversation | package 3 |
| Store | Every supplier's product, characteristics, prices, terms | market reads | package 2 |
| Store | Duplicates and overlaps by model, colour, memory, country | the market's sameness key (ADR 0097), not offered to Leo | package 2 |
| Store | The cheapest purchase, combined across suppliers | none | package 2: the purchase plan |
| Store | Place the purchase; check prices, stock and terms first | draft and send with a card that shows only counts | package 2: one card with every line, re-checked at execution |
| Store | Markups; «Мои товары» and «Продажи» in full | `sales.report`; no inventory tools | package 4 |
| Admin | All suppliers' and stores' data, their correspondence and conversations with Leo | aggregates only (AG-D5) | package 5: LO-D6 |
| Admin | Analyse the platform, act on its processes | aggregates; no actions | package 5 |

## 2. Package 1 — the foundation (done)

- **Autonomy** (LO-D1): `domain/autonomy.py`, `application/auto_actions.py`, the round's writes in
  the model's order (`card_proposals.py`, `tool_round.py`), `approved_via = 'auto'`, the switch
  `agent_settings.autonomy` (migration `254ed64cb1fd`), the card's `auto`, «Сделано Leo» on the
  settled card and the switch in Settings › Leo in 16 languages.
- **Untrusted counterparts** (LO-D2): the `mail` and `message:foreign` labels; mail and messenger
  carriers in the injection corpus and the `content.injection` dataset.
- **Role** (LO-D3): the company line of segment 4; `leo-policy@2026-12-14` in `infrastructure/policy.py`.
- **Catalogue SQL** (LO-D4): `core/db/sql_guard.py` and `core/db/sql_writes.py`; Leo's SQL reads by side
  (`catalog/channels/agent_sql.py`); `catalog.change_rows` (`agent_rows.py`); the `catalog_sql` toolset.
- **Orders** (LO-D5): `orders.status` for both sides, compensable.
- **Tests:** autonomy end to end (`tests/features/agent/test_autonomy.py`), catalogue SQL reads and
  row changes (`tests/features/catalog/test_agent_sql.py`, `test_agent_rows.py`), the safety suite's
  new channels, the settings API, the policy's pinned digest.

## 3. Package 2 — the store's purchasing (done)

- **Market offers** (`catalog/contracts/market_offers.py`, `MARKET_OFFERS`): every supplier's
  orderable listing that holds the words of a product — a number apart from its unit, so «256GB»
  finds «256 GB» — at the price an order is charged now, with the stock left after reservations,
  the country of the offer the price comes from, every country the supplier has it from, the
  sameness key (ADR 0097) and the supplier's minimum order.
- `catalog.compare` (read, store): the listings grouped by exact product, with each supplier's
  price, stock and country, the cheapest, the spread, overlaps and duplicate listings.
- `orders.plan_purchase` (read, store): each wanted item resolved to one exact product — words that
  fit several come back as variants to choose from, never guessed — then the cheapest allocation
  under stock and minimum orders (`orders/domain/purchase_plan.py`): every set of suppliers is
  tried, a set is filled from its cheapest listings, and a set short of a supplier's minimum is
  repaired by the cheapest moves. The answer carries `exact`, a certificate that no set could do
  better, and the saving against the best single supplier.
- `orders.purchase` (write, irreversible): the planned lines frozen on one card with every line,
  price and the total; refused when a price moved, stock is short, a minimum is not met or the
  store's draft holds other lines; on approval checked again, put into an empty draft and sent —
  one order per supplier — and a failure empties the draft.
- In the store's cabinet the products, suppliers and purchases pages bring `catalog` and `orders`.
- **Tests:** the planner against a brute force over every allocation of small random markets
  (`tests/features/orders/test_purchase_plan.py`); comparison, split plan, variants, purchase,
  refusals and minimums on a real database (`test_agent_purchase.py`).

## 4. Package 3 — the supplier (done)

- `catalog.edit_products` (write, reversible — Leo makes it itself in a clean run): up to 50
  products at once — name, brand, category, memory, colour, purchase price, stock, the sale price
  the stores see — through the catalogue's own product edits; the card lists every field before
  and after, each product changes in its own transaction with its listing rebuilt, and a refused
  product does not stop the others.
- `orders.store_history` (read, supplier): one store's orders with the supplier, statuses, the
  revenue without cancelled orders, the average order, the first and latest order, the days since
  it last bought and the products it buys most.
- `messages.write_to` (write, compensable — always a card): one message to one or up to 50
  counterparts, opening each conversation that does not exist yet; the card names every recipient
  and shows the text; each message is sent once, and the answer says who got it.
- The supplier's stores page brings `stores`, `orders` and `messages`.
- **Tests:** `tests/features/catalog/test_agent_edit.py`, `tests/features/orders/test_agent_store_history.py`,
  `tests/features/messaging/test_agent_write_to.py`.

## 5. Package 4 — the store's own goods (done)

- A toolset `inventory` for the store (`inventory/channels/agent_*.py`): `inventory.products`
  reads «Мои товары» with stock, cost, retail price and the store markup; `inventory.edit` sets
  the category, retail price or units on hand of up to 100 goods (the correction is worked out
  from bought and sold, and only the named fields change); `inventory.add` adds manual items; `inventory.markup`
  sets the store markup — all reversible, so Leo makes them itself in a clean run;
  `inventory.remove` deletes manual items or hides bought goods from «Мои товары» (their orders
  stay) either by up to 50 ids or for every good at once with `all: true`, and always waits
  for one card.
- The store's «Мои товары» page brings `inventory` and `analytics`.
- Categories: `inventory.categories` lists categories with counts, `inventory.products` filters
  by category and pages through large assortments with `next_cursor`, `inventory.edit_category`
  creates, renames, moves, marks up or sets stock for a whole category, `inventory.edit` moves
  goods between categories (including uncategorized) in batches up to 100, and
  `inventory.delete_category` deletes a category on a card.
- **Tests:** `tests/features/inventory/test_agent_tools.py`,
  `tests/features/inventory/test_agent_categories.py`.

## 6. Package 5 — the administrator (done)

- **Who gets what** (`core/agent_tools/operator.py`): a spec marked `operator` is offered to the
  platform operator alone, never on MCP, and its write is never reversible — every one waits for a
  card; `operator_only` refuses any other caller. `core/idempotency/operator_writes.py` binds an
  admin operation as a write: the target and its name frozen at planning, one card wording per
  operation, the operation once per idempotency key.
- `oversight`: `oversight.people` (identity), `oversight.leo_threads` and `oversight.leo_thread`
  (agent; read in the person's transaction with `leo_threads_listed` / `leo_thread_read`),
  `oversight.conversations` and `oversight.conversation` (messaging; one `conversation_read` row per
  person whose words were shown). Migration `f8ac64020771` widens the audit log's actions.
- `marketplace`: `marketplace.orders` and `marketplace.trade` (orders, read by the sweep role of
  the agent worker), `marketplace.offers` (catalog).
- `moderation`: `admin.block_account` / `admin.unblock_account` (workspaces),
  `admin.block_person` / `admin.unblock_person` (identity), `moderation.complaints`,
  `moderation.complaint`, `admin.settle_complaint`, `admin.sanction` (complaints).
- `support_desk`: `support_desk.tickets`, `support_desk.ticket`, `admin.reply_ticket`.
- `pricing`: `admin.create_promo`, `admin.switch_promo` (billing). Plans stay read-only for Leo.
- Admin pages bring their toolsets (`/admin/support` → `support_desk`, `/admin/complaints` →
  `moderation`, `/admin/users` → `oversight` and `moderation`, `/admin/dashboard` → `platform` and
  `marketplace`, `/admin/plans` → `platform` and `pricing`); the operator's cards are decided under
  `/v1/admin/agent/actions`; the policy names the new scope.
- **Tests:** every operator tool's guard, audit rows and once-per-key execution on a real database;
  the audit log accepts every action; the operator's four channels of untrusted text in the
  injection corpus and the safety suite; the cabinet decides an operator's card under the admin's
  routes.

## 7. Gates of every package

The backend gate (`python-doctor` 100, `mypy` strict), the frontend gate (`npm run doctor` 100), the
agent's deterministic evaluation suites, the model-facing English test, and the file-length rule.
