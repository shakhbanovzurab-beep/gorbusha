# Universal price intake

The pipeline behind `features/catalog/domain/price_intake/`: it reads arbitrary supplier
`.xls`/`.xlsx` workbooks and other price-list formats, analyses every sheet with the model
against the canonical product/offer schema, and produces one validated `CanonicalRow` per
offer. The deterministic parsers are the fallback and the executor of the model's plan; a
fingerprint cache removes repeated model calls for the same sheet structure.

## Flow

```text
file bytes
  -> PriceFileReader          normalized cells, merged ranges expanded, invisible spaces removed
  -> model sheet analysis     every sheet: layout (table / blocks / text) + canonical field map
                              cached by fingerprint; invalid/unavailable plan falls back to code
  -> executor
       table   -> parse_table          columns + price meanings from the plan
       blocks  -> parse_planned_blocks offer-row columns, heading rows above
       text    -> model line extraction, or parse_text_sheet without a model
  -> CanonicalRow / QuarantineEntry
  -> FileResult with counters
```

The model sees the first rows of **every** sheet and maps them to the target database
schema: product name, brand, category, storage, color; offer prices by meaning and currency,
SKU/barcode, stock, availability, delivery date, region/country and supplier. The known brand
is taken from the sheet name, a mapped brand column or the model's reading and included in
the offer name (`Samsung A075 F/DS 4+ 64Gb Black`). Fields whose meaning is not unambiguous
are returned as null and omitted; the meaning of a lone price is kept only when the file name, the
sheet name or the text states it, and is `base` otherwise (`price_meaning.py`, ADR 0124); the schema
is never forced to a fixed file template. A block plan that leaves more lines without a price than the code's own
reading does is dropped for that reading (`application/price_intake/block_reading.py`), a cached plan too. The plan is validated against the sheet and applied by code; rows the
plan or the code cannot read go back to the model as line batches with their context. When
the model is unavailable, routing and parsing run deterministically and failed rows stay in
quarantine with a reason code.

## Canonical row

`CanonicalRow` (Pydantic v2) has `brand`, `model`, `ram_gb`, `storage_gb`, `color`, `sku`,
`price`, `currency`, `price_type` (`retail` / `wholesale` / `purchase` / `preorder` /
`base`), `region` (ISO 3166-1 alpha-2), `stock_qty`, `availability` (`in_stock` /
`preorder`), `delivery_date`, `category`, `supplier`, `raw_name` and `raw_payload`. It is
the row shape intended for the PostgreSQL catalogue and store tables; `raw_payload` keeps
the source cells and row number. A non-numeric stock cell such as `>5` keeps the meaning
without inventing a number: `stock_qty` stays empty and `availability` is `in_stock`.

A file never fails because of one row. Each bad row becomes a `QuarantineEntry` with its
sheet, row number, code and original cells. The codes are `name_missing`, `price_missing`,
`no_price`, `offer_unparsed`, `orphan_offer`, `invalid_row`, `llm_line_missing`,
`no_column_mapping` and `sheet_failed`.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `PRICE_PARSER_LLM_ENABLED` | `true` | disable all model calls |
| `PRICE_PARSER_MODELS` | GLM 5.3 Flash, DeepSeek V4 Flash | fallback models when the `price_import` role has no model |
| `PRICE_PARSER_BATCH_SIZE` | `40` | lines per extraction call |
| `PRICE_PARSER_CONCURRENCY` | `4` | extraction calls at once |
| `PRICE_PARSER_MAX_MODEL_ROWS` | `4000` | model line budget per file |
| `PRICE_PARSER_TIMEOUT_SECONDS` | `90` | one model call |
| `PRICE_PARSER_MAX_OUTPUT_TOKENS` | `16384` | answer budget |

The model is the operator's `price_import` role from Admin > AI models; calls go through
`CoreServices.ai` on zero-retention endpoints and are billed as «Импорт прайсов».

## Cache

`structure_fingerprint` hashes the sheet width, column type distribution and header-like
rows, never the changing price cells. A sheet plan is stored in the platform cache for 90
days; line extraction batches are cached by their content and prompt version. The next
upload with the same structure and the same lines costs no new model calls.

## Tests

```bash
cd backend
uv run pytest tests/features/catalog/test_price_intake_*.py -q
```

The suites cover primitive parsers, routing, the model plan for every layout, all example
workbooks in `../prices`, the fingerprint cache, structured-output fallbacks and the
deterministic fallback when the model is down.
