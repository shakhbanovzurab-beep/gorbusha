# LEO-operations — Leo as each role's operational assistant

- **Status:** package 1 done on 2026-12-14 (awaits the owner's «Принято»); packages 2–5 todo.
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

## 3. Package 2 — the store's purchasing

- A catalogue contract over the market: the offers of the products identical to a description, by
  the sameness key and the country, with price, stock, supplier and the supplier's minimum order.
- `catalog.compare` (read): duplicates and overlaps across suppliers for one product or a list.
- `orders.plan_purchase` (read): the exact cheapest allocation of a list of wanted items across the
  suppliers' offers under stock and each supplier's minimum order (an integer program small enough
  to solve exactly: a few suppliers, tens of lines), with what could not be matched, what is short
  and the saving against the best single supplier.
- `orders.purchase` (write, irreversible): the plan placed on one card — every line with its
  supplier, quantity, price and sum, each supplier's subtotal and the total; at execution every
  price and stock is re-checked, and a changed one fails the item instead of buying blind.
- The store's market pages bring the toolsets; evaluation scenarios for the purchase flow.

## 4. Package 3 — the supplier

- `catalog.edit_products` (write, reversible): name, brand, category, memory, colour, price and stock
  of up to 50 products by key, the card listing each change before and after.
- `stores.profile` (read): one store's profile and its history with the supplier — orders, revenue,
  last order, average order, top products.
- Messages to a store or supplier with no conversation yet, and one message to several of them on
  one card.

## 5. Package 4 — the store's own goods

- `inventory.products` (read), `inventory.edit` (write): retail prices, stock corrections, own items;
  `inventory.markup` (read, write) over ADR 0082's markup; `store_products` in the analytics allowlist.

## 6. Package 5 — the administrator

- Read toolsets over every account: accounts with their figures, orders, sales, catalogues, the
  messenger's conversations and people's Leo threads — each read of a person's content written to
  the operator's audit.
- Admin operations on cards: block and return accounts and people, support replies, complaints and
  sanctions, plans and promo codes.

## 7. Gates of every package

The backend gate (`python-doctor` 100, `mypy` strict), the frontend gate (`npm run doctor` 100), the
agent's deterministic evaluation suites, the model-facing English test, and the file-length rule.
