# shop_bot

The public Telegram showcase of a supplier or a store (ADR 0081). The bot connection,
encrypted token and webhook live in `api_access`; this slice receives every verified update
first and answers while the showcase is enabled. When it is disabled, the previous staff
commands keep working.

## Scope

- A supplier shows its published listings at the sale price; a store shows its own
  assortment at the retail price. Purchase price, markup, internal ids and **supplier
  names** never leave the platform or reach the bot.
- On `/start` the buyer introduces themselves: the name and Telegram username are taken
  from Telegram when present, the phone (message or Telegram contact button) and delivery
  address are asked once and saved in `shop_customers`. The «Мои данные» menu edits any
  field; checkout reuses the saved profile instead of asking again.
- A buyer browses categories, searches in several words with an optional `до`/`от` price
  range, opens a card, adds goods to a basket and submits a request. No online payment.
- The buyer's menu is a two-column button grid: «Каталог» / «Поиск», «Избранное» /
  «Корзина», «Мои заказы» / «Мои данные», «Связаться» / «Скачать прайс». No bot name,
  store description or prompt is printed above the menu; «Связаться» renders the store
  description and contacts with emoji. Categories and supplier model lines also use the
  two-column grid. A
  supplier's «Каталог» opens model lines: «iPhone 16», «iPhone 17 Pro», «MacBook Air 13»,
  «Samsung» and so on. The family classifier reads the name and brand, normalizes known
  lines and leaves the rest to a small AI batch; its cache keeps the catalogue fast.
- Telegram's native «Меню» button opens the command list: `/start` (onboarding or menu),
  `/catalog`, `/search`, `/favorites`, `/cart`, `/orders`, `/profile`, `/contact` and
  `/download` (the brand workbook «Скачать прайс») open their sections directly while the
  showcase is enabled. When it is closed the same button lists the staff commands of the
  account kind instead. Opening or closing the showcase updates the button and commands
  through `api_access` without blocking the settings save.
- A store's «Каталог» mirrors the live **platform category tree** of `/store/my-products`
  (including created empty categories): a parent category opens only its subcategories
  (marked `▸`) and never shows products; a leaf category shows its products, with «← Назад»
  returning to the parent category. Category callbacks carry the platform category id; the
  bot re-reads the tree on every screen, so renames, moves, new or deleted categories appear
  without a separate bot structure. Products are never classified automatically. When the
  store has no categories, the catalogue opens with all products immediately and hides the
  «Категории» button.
- Catalogue pages sort goods by price («Цена ↓» / «Цена ↑»): a store category asks
  `STORE_ASSORTMENT.storefront(sort=…)` for price-ordered cursor pages, a supplier's all
  goods and model line sort in `shop_bot`. «Все товары» navigates with «← Назад» and
  «Вперёд →»; the session keeps a bounded cursor history so Back returns to the previous
  page and then to the categories.
- **Calibrated search:** a structured query planner reads price bounds (`до`/`от`,
  `10000-20000`, `15к`, `50 тыс`, ₽), in-stock intent, brand aliases, generic synonyms
  (`телефон` → phone/iPhone, `ноутбук` → MacBook) and small typos, then ranks every
  visible product (`STORE_ASSORTMENT.all_products` is one read). Price superlatives such
  as «найди самый дорогой товар в каталоге» are answered deterministically with the exact
  most-expensive or cheapest product card, including optional brand/budget filters, both
  with and without the AI assistant; a query with no matches says so instead of showing
  arbitrary goods. `search_plan` owns interpretation and `search_rank` owns filtering and
  relevance.
- **Search mode is persistent.** «Поиск» and `/search` show «Напишите название, бренд или
  модель — найдём в каталоге!» and listen for every following text message without
  pressing Search again, until «Выйти из поиска», a slash command, a document or another
  section's button. The mode uses the existing `browse` session state with `search: true`;
  product cards opened from results keep the mode, while Cart, Catalog, Favorites, Orders,
  Profile, Contact and Menu leave it.
- **Excel exchange:** «Скачать прайс» sends `gorbusha-catalog.xlsx` with one sheet per brand
  (supplier brand or derived from the product name, unknown goods under «Другое») and
  columns for the selection mark, quantity, SKU, name, brand, model, storage, colour,
  price and stock. A buyer edits the file locally, marks rows with `✓`/`✕` (or `x`/`+`),
  sets a whole quantity and sends it back as a Telegram document. The bot reads it in a
  worker thread, matches SKUs/names against the live catalogue, checks stock against the
  basket already collected, adds valid quantities to the cart at the current price, and
  reports every invalid row (unknown product, bad quantity, missing stock, price change).
  Files over 10 MB, zip bombs, wrong formats and empty selections are refused with a
  clear message. `api_access`'s `BotSender` gained `send_document`/`download_document`
  over Telegram `sendDocument`/`getFile`.
- **Large baskets** stay within Telegram's message and inline-keyboard limits: the cart
  shows 8 positions per page with «← Назад» / «Вперёд →» pages and keeps «Оформить» on
  every page; changing a quantity keeps the current page. The confirmation and the
  manager's request card show the position and unit count plus a bounded item preview,
  so a basket with hundreds of positions can still be submitted.
- Adding a good changes the card's own «В корзину» button to «Добавлено» for half a
  second, then returns it; no separate notification is sent. If the basket would exceed
  the stock shown in `/store/my-products`, the button shows «Доступно N шт.» for half a
  second and the quantity is capped; the basket and checkout recheck live stock before the
  request is placed.
- A card names the model line, storage, colour and country in the `Страна:` field with the
  flag and Russian country name (`Страна: 🇦🇪 ОАЭ`); the offer's countries are shown as flags
  and names (`Страны: 🇯🇵 Япония, 🇮🇳 Индия`). Product buttons in catalogue pages, categories,
  search and favorites put the flag right after the product name (`… 🇦🇪 — 43 155 ₽`).
  Country buttons open the chosen country's best in-stock offer, and «В корзину» then takes
  that country's price and stock. A store's product carries the country saved on its row.
- A buyer keeps goods in **favorites**: the card toggles «В избранное» / «В избранном»,
  the list opens from the menu, and a favorite opens as the same card, where it can go to
  the basket. The row is a snapshot (ref, SKU, name, price, currency), so a vanished good
  still shows and can be removed.
- The store names a product's **category** in its own card or when adding a manual item;
  a supplier's category comes from its published listing. Store categories come from the
  store's product categories, not from the AI classifier.
- The **assistant** answers questions over the products the search found. It needs the
  buyer's explicit consent before the first cross-border call, is limited per buyer and
  uses the OpenRouter model from `SHOP_BOT_AI_MODEL` (`deepseek/deepseek-v4.1-flash-1017`
  on staging); without that setting the smart search still works.
- A submitted request is recorded only as a **Telegram sale** in `/store/sales` through
  `OPEN_SALES.record` (channel `telegram`, line cost, total, margin, buyer and bot
  username), never in the store's purchase orders `/store/orders`. New, confirmed, packed
  and shipped requests stay `pending`; `done` becomes `paid`, `cancelled` becomes
  `refunded`, and the sale row follows every bot status change. New requests are not sent
  to a Telegram manager chat: the request with the buyer's name, phone, Telegram username
  and address appears only in the platform (the sale's contact block), while the buyer
  gets after sending the request «Ваша заявка на рассмотрении. Продавец проверит и
  подтвердит актуальные цены перед оплатой» and every status change — the bot's price is
  preliminary until the seller confirms it. The «Чат менеджера» setting stores the
  manager's Telegram username (not a chat id); «Связаться» shows that username with a
  «Написать @username» button opening `https://t.me/<username>`. Old purchase-order
  mirrors are hidden from `/store/orders` by migration `957e29dbd828`.
- When the store's markup, price list or a good's price changes, the sales slice reprices the
  `pending` sales and `RequestOrigin` (`SALE_ORIGINS`) gives their requests the same prices in
  the same transaction. Deleting a sale deletes its request with it. A request is placed at the
  prices of its own transaction (`STORE_PRICES`), and a store's basket and favorites show the
  current prices ([ADR 0124](../../../../../docs/adr/0124-pending-sales-follow-the-store-s-prices.md)).
- The store edits the lines of a sale awaiting payment in `/store/sales`; `RequestOrigin.sale_edited` gives
  the request the same lines and total in the same transaction, and `shop_bot.order.items_changed` queues a
  message to the buyer with the new composition ([ADR 0129](../../../../../docs/adr/0129-the-store-edits-an-order-awaiting-payment.md)).
- The last line of a product card is «Предзаказ» for a good in stock and «Нет в наличии» otherwise.
- **After confirming a request** the checkout card is replaced in place by the request
  status message with a «В меню» button beneath it; no duplicate confirmation stays
  above. That message deletes itself after 10 minutes (`ACCEPTED_DELETE_SECONDS`), unless
  the buyer opens the menu from it first. `BotSender` gained `delete` for that expiry.
- A supplier's **minimum order** (`supplier_profiles.min_order`) is checked against the
  basket total in the cart and again before submitting, so a request below the minimum is
  never placed. A store has no minimum.
- The showcase is public: any Telegram user may browse and submit a request without a
  platform account.

## Tables

`shop_bot_settings`, `shop_customers`, `shop_carts`, `shop_cart_items`, `shop_orders`,
`shop_order_items`, `shop_sessions`, `shop_favorites`. All rows are account-scoped with
company isolation; a favorite is unique per buyer and ref. `shop_customers` keeps the
saved profile (`name`, `username`, `phone`, `address`); `shop_order_items.cost` snapshots
the purchase price for the sale and `shop_orders.customer_username` snapshots the buyer's
Telegram username; `shop_orders.bot_username` names the bot that took the request. Sales
carry the buyer contact snapshot (`customer_phone`, `customer_username`,
`customer_address`) for Telegram requests. The store's category lives on
`store_products`; the profile fields and sale snapshot columns were added by migration
`e5f6a7b8c9d0`, manager username and buyer contacts by `f9d8c7b6a5e4`. The request number
comes from `shop_order_number_seq` (`БТ-00001`).

## Routes

- `GET /v1/shop-bot`, `PATCH /v1/shop-bot` — settings; the `team` permission.
- `GET /v1/shop-bot/orders`, `GET /v1/shop-bot/orders/{id}`,
  `PATCH /v1/shop-bot/orders/{id}` — the buyer's full requests; the `orders` permission.
  The store's sales section reads the Telegram sale rows synchronized from these requests;
  purchases `/store/orders` contain only orders to suppliers.
- The bot itself speaks through `api_access`'s existing webhook and polling; no second
  webhook URL exists per token.

## Contracts

- `SHOP_BOT` — the handler `api_access` calls before its staff commands.
- `BOT_SENDER` — the sending transport `api_access` binds.
- `STORE_ASSORTMENT` — the store's public assortment (with categories and line cost, no
  supplier name), owned by `inventory`.
- `OPEN_CATALOG` — the supplier's published listings and categories, owned by `catalog`.
- `OPEN_SALES` — recording each bot request as a Telegram sale in `/store/sales`, owned by
  `sales`.

## Merged positions (ADR 0125)

A position merged with a supplier's good has the good's key as its reference. `ShopProduct.aliases` carries
the references it had before, so baskets and favorites keep finding it.

## Deliberately absent in this first release

Photographs, online payment and translations. Stock is not reserved when a request is
submitted; the sale stays `pending` until the manager finishes the request, and the
request stays a buyer's request rather than a platform purchase order.
