# Price-list workbooks and the tables that hold them

Three supplier workbooks in the repository root describe the same market in three shapes.
The catalogue already had the product and offer tables; this note records what each file
contains, how a parsed offer maps onto them, and the source columns added in
`a9b8c7d6e5f4`.

## What is in the files

### `Price - List 16.11.26.xlsx`

One sheet, `Apple`, 1 179 spreadsheet rows (318 product headings and 543 offers; the rest
are blank spacer rows). A product heading is one cell; under it one or more offers carry
five cells:

| SKU | date | place | price | quantity |
|---|---|---|---|---|
| `MTP03 HN/A` | `18 Nov` | `🇮🇳 IN` | `52 360` | `35` |
| `MYE73 HN/A` | `18 Nov` | `🇮🇳 IN` | `59 890` | `16` |

Dates seen: 18, 19, 20 and 23 November. Quantities are 1–493. Places are ISO country
codes with a flag, or a category emoji (`🎧`, `🖱`, `🖊`). Every offer has an SKU and a
price; the quantity is never zero.

### `ПРЕДЗАКАЗ 16.11.xlsx`

Ten brand sheets: Apple, Xiaomi, Samsung, OnePlus, Meta, Google, Honor, Whoop, HP, Lenovo.
Each sheet alternates one product heading and one or more offer lines:

```text
iPhone 15 128Gb Black
18 Nov 🇮🇳 52050
18 Nov 🇦🇪 52900
```

An offer has a date, a place and a price; it has no SKU and no quantity. The sheet name is
the brand; some product names omit it (`A65 F/DS …`, `Omnibook …`, `Idea Tab …`). Category
emoji flags (`👓`, `🎧`, `⌚`) are places without a country.

### `в наличии 16.11.xlsx`

One sheet, `Лист1`, 116 single-line rows:

```text
15 128GB Black 🇮🇳   51 700
Apple Watch SE 3 40 Midnight 2025 S/M MEH94   18 500
AirPods 4   8 300
```

The line is a product name (model, storage, colour, sometimes a model code), an optional
country flag and a price. There is no quantity and no explicit brand; the contents are
Apple, and the short model numbers (`14`, `17 Pro Max`) are iPhones. Prices are separated
from the name by one or more spaces or non-breaking spaces. Some rows have no country at
all (AirPods).

## Where a parsed row goes

The existing catalogue schema is the normalised home for the data; the migration adds the
source and price date that were previously discarded.

| workbook field | table.column |
|---|---|
| file | `price_lists.file_name`, `kind` (`price` / `preorder` / `stock`) |
| parse run, counters, row errors | `price_list_imports.stats`, `.errors`, `.status` |
| product name | `catalog_products.name`, `key` |
| sheet brand | `catalog_products.brand` |
| storage | `catalog_products.storage` |
| colour | `catalog_products.color` |
| category | `catalog_products.category` |
| SKU | `product_offers.sku` |
| price | `product_offers.price` |
| currency | `product_offers.currency` (default `RUB`) |
| printed date | `product_offers.price_date` |
| quantity | `product_offers.stock` |
| stock-list presence | `product_offers.in_stock` |
| country flag/code | `product_offers.place_kind = 'country'`, `place_code` |
| category emoji | `product_offers.place_kind = 'category'`, `place_emoji` |
| sheet and row | `product_offers.source_sheet`, `.source_row` |
| full original line | `product_offers.raw_line` |

`product_offers` belongs to one `price_list_id` and one `vendor_id`; `price_date` plus
`org_id` has an index for "what did this supplier quote on that day". `price_lists.kind`
separates the three files, so the same product can have a price, a pre-order and a stock
offer without mixing them.

### The added columns

```sql
ALTER TABLE catalog_products
  ADD COLUMN color text;

ALTER TABLE product_offers
  ADD COLUMN currency    text NOT NULL DEFAULT 'RUB',
  ADD COLUMN price_date  date,
  ADD COLUMN in_stock    boolean,
  ADD COLUMN source_sheet text,
  ADD COLUMN source_row   integer,
  ADD COLUMN raw_line     text;

CREATE INDEX ix_product_offers_org_price_date
  ON product_offers (org_id, price_date);
```

Checks keep the text fields bounded (`color` 60, sheet 120, raw line 2 000), the currency
three characters and the row number positive. The full migration is
`2026_11_24_a9b8c7d6e5f4_price_import_fields.py`.

## Parsing rules that follow from the files

- A line that starts with a date (`18 Nov`) is an offer line; the line before it is its
  product. An offer line belongs to the last product heading until a new heading appears.
- A date without a year is stored in `price_date` using the workbook's year (the file name
  carries `16.11.26`; otherwise the import year), never the current clock at read time.
- The last number on a line is the price; preceding digits before a storage token are not
  price. `52 360`, `52050` and `52 360` with NBSP are the same amount.
- A two-letter regional-indicator pair is a country; a single category emoji is
  `place_kind = 'category'`.
- In the stock workbook the brand is inferred from the product text (`Apple Watch`,
  `iPad`, `MacBook`, `AirPods`) and, for a bare model number (`14`, `17 Pro Max`), it is
  `iPhone`.
- The stock workbook has no quantity: `in_stock = true`, `stock = null`. A pre-order has
  no quantity either: `stock = 0`, `in_stock = false`.

## Import behaviour

The parser now reads all three shapes: header tables, branded price/pre-order blocks and
the headerless stock list (`15 128GB Black 🇮🇳 51 700`). The upload form takes the kind from
the filename (`ПРЕДЗАКАЗ` → `preorder`, `в наличии`/`stock` → `stock`, otherwise `price`).
Imports for one account are serialized by a transaction advisory lock, so two files cannot
create the same product key in parallel; an unexpected failure marks the list `failed`
instead of leaving it `processing`. A stock list still updates the vendor's existing offers
and adds a priced offer for the products it names when one is missing.

The printed date, currency, source cell and match confidence are stored when the row has
them; filling the remaining source columns from every parser shape is the next step.

## Suppliers

The Suppliers tab lists every vendor with its price-list and offer counts and the date of
the last upload. A vendor is created there or from the upload form; `PATCH
/v1/catalog/vendors/{id}` renames it while its files and offers stay, and `DELETE` removes
it together with its price lists and offers. Products that another vendor still offers stay
in the catalogue and are re-priced from the remaining offers; orphan products disappear.

## Re-parsing and bulk actions

`POST /v1/catalog/price-lists/{id}/refresh` queues the stored file again without a new
upload: the current offers stay until the new run succeeds, a running import answers
`price_list_processing`. `PATCH /v1/catalog/price-lists/{id}/vendor` moves the list and its
offers to another supplier and re-prices the affected products; the table's supplier cell
is that selector, disabled while the import is running. The Prices tab selects any number of files with checkboxes and
re-parses or deletes them together; a bulk delete asks once and keeps products that other
price lists still offer.
