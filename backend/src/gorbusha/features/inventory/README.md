# inventory

The store's own assortment — «Мои товары» (G11.1). A store sees the goods it bought on
the platform, the goods it added by hand, their stock and the retail price it sells at.
The section is the store's side of the marketplace: the supplier's catalogue ends at the
order, and the store's catalogue starts at the delivery.

## Read model

The list is built from three sources, never written by this slice:

- `orders.store_purchases` (the orders slice) returns the lines of the store's delivered
  orders: product, SKU, name, supplier, quantity, purchase price and delivery moment;
- `sales.store_sales` (the sales slice) returns the paid quantity of each SKU;
- `store_products` holds the store's own decisions: a retail price and a stock correction
  for a bought product, or a manual item with its own SKU, name, prices and stock.

The stock of a bought product is `delivered − paid + correction`; a manual item's stock is
`its stock − paid`. A sale without a SKU changes no stock. The latest delivered line sets
the purchase price and the supplier of a bought product.

## Table

`store_products`: one row is either a manual item (`product_id` is null, `manual` true,
SKU and name are set) or the settings of a bought product (`product_id` is set, `manual`
false). The table is company-isolated; the unique keys are `(org_id, product_id)` and
`(org_id, sku)`.

## Markup

`GET/PUT /v1/store/markup` stores one account-scoped markup (percent or fixed). It prices
every good without an explicit retail price, including goods in «Мои товары». A percentage
markup rounds the final retail price up to the nearest 50 roubles (ending in 00 or 50); a
fixed markup adds the sum and rounds half up to a whole rouble. An explicit retail price — set
on the product or by the bulk "Наценка, %" edit — replaces the global markup and is not
marked up again; the bulk percentage uses the same rounding up to 50 roubles. Clearing the
explicit retail price returns the good to the global markup. A good keeps an
explicit price only when it differs from what the markup gives, so saving a card with the price it
showed does not freeze it, and a new purchase price returns a manual item to the markup.

Every writer of a price — the markup, an edit of a good, an import — takes the account's trade lock
and announces the effective prices to `PENDING_SALE_PRICES` in its own transaction, so the sales
awaiting payment change together with the prices or not at all. `STORE_PRICES` gives another slice
the same prices inside its transaction
([ADR 0124](../../../../../docs/adr/0124-pending-sales-follow-the-store-s-prices.md)).

## Categories

`GET/POST /v1/store/product-categories` lists the category tree — every stored category and
every category named on a product — with its parent, direct product count and subtree total;
creating a category accepts an optional `parent_id`. `PATCH /v1/store/product-categories`
renames a category, moves it under another parent (`parent_id`, null for the top level), or
both; a move into the category itself or its descendant is refused. Names are unique in a store,
so products still carry a category by name while the tree gives it a parent. Filtering products
by a category includes its subcategories, and `POST /v1/store/product-categories/bulk` applies
the same stock, markup or category edit as `/v1/store/products/bulk` to every product in the
subtree. `DELETE /v1/store/product-categories?name=…` removes a category and all its
subcategories and returns all their products to «Без категории». `STORE_ASSORTMENT.categories`
returns the same tree with ids and parents for the Telegram showcase, and
`STORE_ASSORTMENT.storefront(category=…)` includes the chosen category's subtree;
`storefront(sort="asc"|"desc")` sorts sellable goods by retail price with a price cursor.

## Routes

`GET /v1/store/products` with `q`, `stock` (`all|in|out|negative`), `limit` and a keyset
`cursor`; `POST /v1/store/products` for a manual item; `PUT
/v1/store/products/purchases/{product_id}` for a bought product's retail price and stock
correction; `PATCH` and `DELETE /v1/store/products/{id}` for a manual item or to clear a
bought product's settings; `DELETE /v1/store/products/purchases/{product_id}` hides a
bought product from the assortment without touching its order history. The caller names
the store panel with `X-Portal-Role`; the `orders` permission is required.

## Leo

Leo's `inventory` toolset covers the same manager: `inventory.categories` reads every category
with its parent, subtree goods count and uncategorized goods; `inventory.products` filters by
category (an empty category means uncategorized) and keyset-pages goods with `next_cursor`, so an
assortment over a thousand goods is read page by page; `view="compact"` returns the whole
filtered list at once as `SKU<TAB>name` lines in one read (`result_budget` 24 000 tokens) for
global classification while the default `full` view stays backward compatible. With `runs_out_days`
or `unsold_days` (ADR 0121; `domain/pace.py`, `application/goods_pace.py`) it answers what runs out
and what does not sell: the pace is the paid sales of the last 30 business days, a good carries the
units sold in them, whole days of stock left, its last sale and last delivery, the most pressing first,
and the totals and `windows` cover every good found. `inventory.edit_category` creates
(optionally under a parent), renames, reparents, moves goods (including to uncategorized), sets
markup or stock for every good in a category and its subcategories — the bulk actions freeze the
exact goods at planning; `inventory.delete_category` deletes one category with `name` or a batch
with `names` (up to 200), also deletes every subcategory inside them, returns all their goods to
uncategorized, shows one card whose title states that subcategories are deleted, and returns a
`BulkResult` with one outcome per category, including covered descendants and partial failures.
`inventory.build_taxonomy` (ADR 0106) builds a category tree of 1–10
levels and files the whole assortment in one transactional reversible action: up to 200
ordered rules map any keyword in a good's SKU or name to a `path` from any top-level
category to the leaf, up to 500 exact-SKU overrides take precedence, category names must be
unique across the whole store and have one parent (names in a path must differ), the plan
freezes every matched good and unmatched explicitly, execution creates/reuses categories and
assigns all matched goods idempotently by effect key, and the result reports created/reused
counts, cumulative assigned/total, unmatched `SKU<TAB>name` lines of still-unfiled goods,
`verified` and `changed` (false when a repeat changed nothing). Any number of top-level
categories is allowed (for example brands at the top), existing categories are reused by
matching path and parent, and goods already in any leaf category stay filed, so a caller
refines unmatched goods with later rules or overrides; invalid paths or existing-parent
conflicts return one English `problem` listing the unique path problems to fix at once.
The result also counts the goods filed in each category (`filed`) and names the goods it moved that
fit more than one rule (`overlaps`; the first rule won). `settled=true` — everything filed, no
overlap — marks the task complete in Leo's progress state (ADR 0120).

`inventory.edit` takes `changes` or a `rule`. `changes` lists up to 100 goods by id, with a category
per good if wanted (empty clears it); it reports `changed=false`
and `done=0` for values already in effect, and names missing change indices and
`product_id`/`id` values in `not_found` errors. A `rule` (ADR 0120; `channels/agent_rule_plan.py`,
`domain/repricing.py`) makes one change over any number of goods: they are chosen by `everything`,
category with its subcategories, supplier, words of the name or stock, less `except_skus`, and get a
percent, an amount or a markup over cost, rounded if asked, or a category. The server freezes the
goods with their new prices when the action is planned and writes them in one transaction; a category
or supplier the store does not have refuses the whole rule. The answer counts the goods matched,
changed, left without a price to start from and now below cost, with the stock's value before and
after. `inventory.add` files a manual item into a category; `inventory.remove` deletes up to 50 goods named by row id or every good in
«Мои товары» at once with `all: true` — one planned action and one card, deleting manual
items and hiding bought ones while their orders stay. Category reads and writes run only for a
store account, and every write goes through the Action Gateway's once-per-key ledger and
`inventory` invalidation domain.

## On-demand sales (ADR 0125)

With the account tool `on_demand` the assortment merges the store's goods with `MARKET_SUPPLY` at read time
(`domain/positions.py`): one position per good, the store's own units plus those of the chosen supplier.

- `GET/PATCH /v1/store/supply`: scope (all or selected goods) and the suppliers taken.
- `GET /v1/store/supply/goods`, `POST /v1/store/supply/goods/decisions`: every supplier's offer of a good and
  the store's decision: shown or not, the supplier, a markup or a price.
- `GET /v1/store/supply/needs`: what buyers ordered and nobody has bought yet.

`supply_accounts.py` keeps the store's own balance right when the tool is switched or a position removed;
`supply_purchases.py` links ordered products to goods and settles removed orders. A bought
product is known by `good_id`: one product ordered from two countries is two bought goods.

### Categories of the suppliers' goods (ADR 0128)

A supplier's good takes a category the store already has; the broadcast never creates one.
`domain/placement.py` walks the store's tree and stops at the most exact category that nothing about the good
contradicts; `domain/filing.py` puts the store's rules above it and the model's answers below. The place is
computed on every read (`application/supply_filing.py` remembers the latest trees), so a renamed or moved
category needs no refiling.

- `GET /v1/store/supply/categories`: every model of the broadcast with its category and who chose it, the
  unplaced first, and `leftovers` — categories the broadcast may have created before 2026-12-24.
- `POST /v1/store/supply/categories/moves`: file goods by SKU, or whole models and lines by `subjects`
  together with what suppliers bring later; `automatic` drops the correction.

`inventory.find_unsorted_supply` runs every 10 minutes and queues `inventory.sort_supply` for each store with
the broadcast on. It asks the `price_import` model about the models the tree left in doubt, once per tree, and
ends at once when the tree and the market are already settled. `application/supply_sorter.py` drops an answer
the good's own facts refute.

## Boundaries

The slice owns no order, sale or catalogue row. It reads orders and sales only through
their contracts and exposes no port of its own. The store frontend reads the API; the
supplier never sees a store's assortment.

## Price-list import

A store's price list is read by the catalogue's intake (`PRICE_LIST_READER`, ADR 0096) in a
background task on the bulk queue (`inventory.import_price_list`). Stored price lists live in
`store_price_lists`: `GET /v1/store/products/price-lists` lists them newest first,
`POST /v1/store/products/price-lists` stores an upload and queues its import, `PUT
/v1/store/products/price-lists/{price_list_id}/file` replaces its file, `GET
/v1/store/products/price-lists/{price_list_id}` opens its linked goods, and `DELETE
/v1/store/products/price-lists/{price_list_id}` removes it. `store_price_list_products` links each
list to the manual goods it brought or updated. Replacing or deleting a list removes only goods no
other list links; matched goods keep their existing category, the category tree stays intact, and
the store's prices reach its pending sales in the import's transaction. A list with a single price
that nothing labels as retail gives the purchase price, and the markup makes the retail one. A replace import that applies no rows removes nothing. Rows are upserted by SKU; a row
without one gets a stable `AUTO-…` SKU from its name. The legacy `POST /v1/store/products/import`
still answers a job at `GET /v1/store/products/imports/{job_id}`, kept a day in Valkey.
