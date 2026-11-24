# Matching one product across suppliers' price lists

A supplier uploads several vendors' workbooks. The catalogue must show one row per real
product, not one row per spelling. Matching is deliberately conservative: a wrong merge is
worse than a duplicate, because it would show a false "cheapest supplier".

## Pipeline

1. **Exact key** — `brand | normalized name`. Whitespace, case, `Gb/GB`, `F/DS`, `12+256` and
   `Wi-Fi` are normalised first.
2. **Alias** — `catalog_product_aliases.normalized` remembers every spelling that already
   resolved to a product, so a later file matches without fuzzy work.
3. **Vendor SKU** — the same non-empty SKU in the account resolves to the same product.
4. **Guarded fuzzy** — the remaining names are compared token by token and by edit distance.
   A candidate must score at least **0.80** and lead the runner-up by **0.035**.

## What must agree

The score never overrides a product characteristic:

| Characteristic | Rule |
|---|---|
| Storage | `128 GB` and `256 GB` never merge; one side missing storage also stays apart |
| RAM | `12+256` and `8+256` never merge |
| Colour | two different known colours never merge |
| Network | `5G` and `4G` never merge |
| Model qualifiers | `Pro`, `Max`, `Plus`, `Mini`, `Air`, `ANC`, `Ultra`, `SE`, `FE`, `Lite`, `Neo`, `Fold`, `Flip`, `Duo` must be present on both or neither |
| Model numbers | `iPhone 15` and `iPhone 16`, `Watch 40` and `Watch 44` stay apart |
| Brand | two known different brands stay apart |

The same normalisation makes `128Gb`, `128 GB`, `128 ГБ` one storage; `12+ 256Gb` and
`12/256GB` one RAM/storage pair; `F/DS` and `F DS` one name; `5-225U` and `5 225U` one model
code. A one-letter typo such as `Blak` still scores 0.823 and joins `Black`.

Examples covered by `tests/features/catalog/test_matching.py`:

- `iPhone 15 128Gb Black` = `15 128GB Black`
- `Poco F8 Pro 12+ 256Gb Black` = `Poco F8 Pro 12/256GB Black`
- `Omnibook 3 BU0305DX 16 Core Ultra 5-225U 8+ 512Gb Silver` =
  `Omnibook 3 BU0305DX 16 Core Ultra 5 225U 8/512GB Silver`
- `Samsung Galaxy S24 Ultra…` = `Galaxy S24 Ultra…`
- but `AirPods 4` ≠ `AirPods 4 ANC`, `iPhone 15` ≠ `iPhone 15 256Gb`,
  `Pixel 9 5G` ≠ `Pixel 9 4G`, `Watch 40` ≠ `Watch 44`.

## What the import writes

- `catalog_products` — one row per resolved product, first spelling as its display name.
- `catalog_product_aliases` — each source spelling, its normalized form, the method
  (`exact`, `alias`, `sku`, `fuzzy`, `new`) and confidence.
- `product_offers` — every vendor's offer, with `source_name`, `match_method`,
  `match_confidence`, `price_date`, `currency`, `stock`/`in_stock` and the source cell.
- `market_listings` — rebuilt from all offers: the cheapest offer (a pre-order line counts,
  because it is still a source you can order from) is the purchase price, the markup gives
  the sale price, and the UI marks that offer "Лучшая". The listing's stock is the sum of
  the offers' known stock, so availability stays visible beside the cheapest price.

## Analytics

`GET /v1/catalog/analytics` aggregates the whole catalogue without loading every offer into
the browser: product/offer/supplier totals, average margin, the price spread, supplier wins,
country offers and the widest price gaps. The analytics tab draws the price, model, country,
category, supplier and stock charts; the browser derives the distributions from the loaded
catalogue and merges the server aggregates for what only all offers know.

The import is atomic: new products, aliases, offers and listings commit together. A stock
list only updates offers that exist and never invents a price; a price/pre-order list
replaces its own vendor's offers.

## Limits and next steps

The parser reads the headerless stock file and the upload form infers `price` / `preorder` /
`stock` from the filename. Ambiguous pairs currently become separate products rather than a
review queue; a "possible duplicate" inbox can be added on top of the alias and confidence
columns without changing the matcher.
