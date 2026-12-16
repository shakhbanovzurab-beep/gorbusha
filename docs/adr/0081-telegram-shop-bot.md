# 0081 — A public Telegram shop for supplier and store accounts

- **Status:** accepted by the owner on 2026-12-02.
- **Context:** the connected Telegram bot is a staff tool (`/price`, `/stock`, `/orders`,
  `/sale`). The owner wants a customer-facing showcase that a supplier or a store opens to
  anyone in Telegram, shows its own goods and takes an order request.

## Decision

1. A new slice `shop_bot` owns the public storefront, its customers, carts, orders and
   conversation state. The existing `api_access` slice keeps the bot connection, the
   encrypted token, the webhook secret and the sending transport; the webhook dispatches a
   verified update to `SHOP_BOT` first, and the staff commands run only when the storefront
   is disabled.
2. Both account kinds get a showcase: a supplier shows its published listings at the sale
   price (B2B), a store shows its own assortment at the retail price (B2C). Purchase prices,
   markup and internal ids never reach the bot.
3. The storefront is public: anyone in Telegram can browse and submit a request without a
   platform account.
4. An order is a **request to the manager**, not a purchase order and not a paid sale. No
   online payment in v1. The manager confirms or cancels it from Telegram or the cabinet;
   the customer is notified of each status change.
5. The first release has no product photographs and is written in Russian; both are
   additive later. Cards use Telegram HTML and inline keyboards.
6. Orders, carts and customer rows are account-scoped; erasure and export are added to the
   account-data registry. Conversation step state is a row in PostgreSQL so a process
   restart cannot lose a checkout.
7. The manager's Telegram username is configured in the storefront settings; it is the
   manager contact in «Связаться» and the authorization for old manager-card callbacks.
   New orders go only to the platform (superseded by the 2026-12-16 amendment).
8. **Smart search** understands several words and a `до`/`от` price range; a supplier's
   search runs over its published listings, a store's over its own assortment. It needs no
   model and works when the AI assistant is off.
9. **The AI assistant** answers only over the products the search found. It runs on an
   OpenRouter model from `SHOP_BOT_AI_MODEL`, is paid by the platform as
   `shop_assistant` and is rate-limited per buyer. Before the first call the buyer gives an
   explicit consent to the cross-border transfer; the timestamp is stored on the customer
   row. The prompt is English and the answer is Russian; the buyer's name and phone are not
   sent.
10. The manager handles requests in Telegram. The cabinet's «Заявки» tab is not part of
    the product (owner's decision 2026-12-02); the HTTP order routes remain for a later
    sales screen.

## Amendment 2026-12-03

- **The buyer's favorites** are a new `shop_favorites` table: one row per customer and ref,
  unique by the pair, holding the card's snapshot (SKU, name, price, currency) so a good
  that vanished from the assortment still shows and can be removed. The card toggles
  «♡ В избранное» / «♥ В избранном»; the menu opens the list, and a favorite opens the same
  card, which adds it to the basket. No favorite is ever read from another account.
- **Categories** belong to the goods: a store sets `store_products.category` when it edits
  a bought product or adds a manual one; a supplier's category stays on its published
  listing. The bot's «Категории» screen lists the categories of the account's sellable
  goods for both account kinds.
- The visible name is **«Ассистент»** in the menu, the consent card and the cabinet. The
  staging route is `deepseek/deepseek-v4.1-flash-1017` through `SHOP_BOT_AI_MODEL`; the
  fallback stays optional, and smart search still needs no model.
- The buyer's menu is six buttons in three rows: «Каталог», «Поиск» / «Избранное»,
  «Корзина» / «Мои заказы», «Связаться». «Каталог» opens the model lines in two wide
  columns — «iPhone 16», «iPhone 17 Pro», «MacBook Air 13», «Samsung», «Huawei/Honor» —
  with no separate «Категории» button. Known Apple lines are normalized by rule; the
  remaining names go to a cached model batch. A card names the model line, storage and
  colour beside the price.
- **«Поиск» is the hybrid engine**: lexical matching by every word, then by each word,
  with Russian brand aliases and the model over the widened candidate list. The model's
  answer is plain text with `**bold**`, rendered by the bot into Telegram HTML, so the
  buyer never sees asterisks. The explicit cross-border consent still comes first.
- **Requests go to the platform's «Продажи -> API»**: a submitted request is mirrored as
  an `orders` row with `source=api` for the manager's cabinet. The manager's Telegram card
  is sent only to a manager chat separate from the buyer; the buyer gets only the
  «Заявка принята» confirmation. (Superseded 2026-12-16: the Telegram manager card is no
  longer sent and the mirror is hidden; the request reaches `/store/sales`.)
- **A supplier's minimum order** (`supplier_profiles.min_order`) is shown in the cart and
  checked when the buyer starts checkout and again before the request is placed. A total
  below it is refused with the missing amount; a store has no minimum.

## Amendment 2026-12-16

- **Buyer profile:** `shop_customers` gains `name` and `address` (and keeps `username`,
  `phone`). `/start` runs a first-run acquaintance: the name and Telegram username come
  from Telegram when present, the phone (message or Telegram contact button) and address
  are asked once and saved. The «Мои данные» menu button shows the profile and edits each
  field; checkout only asks fields still missing and never asks complete data again.
- **Menu and contact:** the menu has no bot name or «Выберите раздел:» title above its
  buttons and gains a «Мои данные» button; «Связаться» shows phone, payment and delivery
  terms formatted with emoji and a «В меню» button.
- **Store categories:** a store's «Каталог» lists the categories of `/store/my-products`
  (created empty categories included) as `cat:<index>` buttons and filters the storefront
  by category; the AI family classifier is not used for store categories. When the store
  has no categories, the catalogue opens with all products and hides the category button.
  Suppliers keep model-line families. `STORE_ASSORTMENT.storefront` accepts `category`;
  `StorefrontProduct` no longer carries `supplier_name` and adds internal `cost`.
- **Stock limits:** adding to the basket or increasing its quantity is capped by the live
  `/store/my-products` stock. When the requested quantity exceeds the stock, the card or
  basket button shows «Доступно N шт.» for half a second and returns; checkout rechecks
  live stock and prices before confirmation and before placing and refuses over-ordering.
- **Sales sync:** every Telegram request is also recorded in `/store/sales` through
  `OPEN_SALES.record`: `channel=telegram`, `external_id=shop-order:<id>`, `bot_username`
  from the verified update, line `cost` from the store assortment, and status mapped
  `new/confirmed/packed/shipped -> pending`, `done -> paid`, `cancelled -> refunded`.
  Each bot order status change updates the same sale row. The existing `orders` mirror
  (`source=api`) and platform order status sync stay in place.
- **Privacy:** supplier names never reach the bot interface, product cards, search or
  orders; the store assortment contract does not expose them and search no longer matches
  them. The assistant prompt uses the storefront title, not the account name.
- **Native Telegram menu:** the bot sets its native menu button (`setChatMenuButton` with
  `type=commands`) and command list (`setMyCommands`) on connect, when the showcase opens or
  closes, and for already connected bots on the first update or 30-second poll tick. An open
  showcase lists
  `/start`, `/catalog`, `/search`, `/favorites`, `/cart`, `/orders`, `/profile`, `/contact`
  and every command opens its section directly; a closed showcase lists the staff commands
  by account kind (`/start` plus `/price`, `/stock`, `/orders` for a supplier; `/start`,
  `/orders`, `/sale` for a store). Menus are best-effort on later changes: a Telegram
  refusal never fails saving the settings.

## Amendment 2026-12-16 — Telegram requests live only in Sales

- **Owner's correction:** a Telegram request belongs exclusively to the store's sales section
  `/store/sales` (channel `telegram`) and to the buyer's history in `shop_orders`; it must
  never appear in the store's purchases `/store/orders`. The earlier `orders` mirror
  (`source=api`), the `ORDER_INTAKE` contract, the `shop_bot.order_status` subscription and
  the platform status sync are removed. Migration `957e29dbd828` hides the old mirrored
  purchase orders from `/store/orders`; the sale rows stay.

## Amendment 2026-12-16 — Telegram categories follow the platform tree

- **One source of truth:** `/store/my-products` owns the nested categories; the bot keeps no
  category structure of its own. `STORE_ASSORTMENT.categories` exposes the platform tree as
  `StorefrontCategory(id, name, parent_id)`, and every Telegram category callback carries
  the platform id. The bot re-reads the tree on every screen and resolves the id again, so
  platform renames, moves, created and deleted categories are reflected automatically.
- **Navigation:** «Каталог» shows the top-level categories; a category opens its
  subcategories (with a `▸` mark when they have children of their own) and the first page of
  products from the category and all its subcategories, with «Ещё →» and «← Назад» to the
  parent. A leaf category shows its products directly; an empty category shows its
  subcategories or «В этой категории пока нет товаров». Suppliers keep model-line families.

## Amendment 2026-12-16 — Menu grid, persistent search, sorting and Excel

- **Menu grid:** the main menu, category lists and model lines stay a two-column button
  grid; the menu gains «Скачать прайс».
- **Persistent search:** «Поиск» and `/search` show «Напишите название, бренд или модель —
  найдём в каталоге!» and treat every following plain text message as the next query
  until «Выйти из поиска», a slash command, a document or a callback to another section.
  The mode stores `search: true` in the existing `browse` session payload; product cards,
  add-to-cart and favorite toggles keep it.
- **Price sorting:** catalogue pages offer «Цена ↓» / «Цена ↑». `STORE_ASSORTMENT.storefront`
  accepts `sort=asc|desc` and returns price-ordered cursor pages; supplier all-products and
  family pages sort by price in `shop_bot`.
- **Search calibration:** `search_plan` parses price bounds (ranges, `к`/`тыс`, ₽),
  price superlatives and in-stock intent, drops conversational filler, maps brand aliases
  and generic synonyms and tolerates small typos; `search_rank` filters and ranks all
  visible goods (`STORE_ASSORTMENT.all_products`). Singular superlatives («самый дорогой
  товар», «самый дешёвый айфон») return the exact product card deterministically without
  an AI call; unmatched queries say nothing was found instead of falling back to arbitrary
  goods. Unmatched search never calls the model with a random candidate set.
- **All products navigation:** «Все товары» replaces «Категории» and «Ещё» with «← Назад»
  and «Вперёд →»; the session carries a bounded cursor history so Back walks previous
  pages and then returns to the categories.
- **Accepted request:** confirming replaces the checkout confirmation card in place with
  «Заявка … принята» and a «В меню» button below it; the message leaves after 10 minutes
  unless the buyer opens the menu from it. `BotSender.delete` removes it.
- **Manager contact and platform-only requests:** «Чат менеджера» stores a Telegram
  username (`manager_username`), normalizing `@name` and `t.me/name`; the bot «Связаться»
  screen renders `@username` and a «Написать @username» URL button. New requests are no
  longer sent as manager cards to Telegram: they reach the platform sale with the buyer's
  name, phone, Telegram username and address snapshot; the order and sale keep the same
  full contact data. Migration `f9d8c7b6a5e4` adds the columns; `manager_chat_id` stays as
  the rollback-only physical column.
- **Excel exchange:** `shop_bot` builds an `.xlsx` with one sheet per brand (supplier
  brand, derived brand for store goods, else «Другое») and selection/quantity columns.
  Uploaded workbooks are read in a thread, guarded by size and uncompressed-size limits,
  matched by SKU/name/brand against the live catalogue, checked against live stock and
  the existing basket, added to the basket at the current price, and reported row by row.
  `api_access` exposes Telegram `sendDocument` and `getFile` through `BotSender`. No
  database migration is needed.

## Consequences

- New tables `shop_bot_settings`, `shop_customers`, `shop_carts`, `shop_cart_items`,
  `shop_orders`, `shop_order_items`, `shop_sessions`, one migration and RLS.
- New ports: `SHOP_BOT` (api_access -> shop_bot), `STORE_ASSORTMENT` (shop_bot -> inventory);
  the supplier catalogue is read through the existing `OPEN_CATALOG` contract.
- New routes for the cabinet: `/v1/shop-bot`, `/v1/shop-bot/orders`.
- The staff commands stay in the code for accounts that have not enabled the showcase; when
  the showcase is on, the same bot is customer-facing only.
- A showcase request stays in `shop_orders`/`shop_order_items` for the buyer's history and
  in `/store/sales` as a Telegram sale; it is not written into platform purchase orders.

## Alternatives rejected

- Online payment in v1: no provider credentials in the target environment.
- A separate bot for the showcase: Telegram allows one webhook per token and the account
  would have to manage two tokens.
- Reusing `orders` for requests: a request has no reserved stock, no supplier price
  authority and no platform account for the buyer.
