# Universal price intake

The pipeline behind `features/catalog/domain/price_intake/`: it reads arbitrary supplier
`.xls`/`.xlsx` workbooks, routes each sheet by its actual shape, and produces one validated
`CanonicalRow` per offer. The model is used only where deterministic code is not enough; a
fingerprint cache removes it from repeated uploads of the same structure.

## Flow

```text
file bytes
  -> CalamineWorkbookReader   normalized cells, merged ranges expanded, invisible spaces removed
  -> classify_sheet           sample of the first 30 filled rows
       table   -> LlmSheetMapper (JSON Schema) + fingerprint cache -> parse_table
       blocks  -> parse_blocks (parent heading, offer lines)         (no model)
       text    -> LlmTextExtractor (batches, JSON Schema)            fallback: parse_text_sheet
  -> CanonicalRow / QuarantineEntry
  -> FileResult with counters
```

The deterministic parsers are the base layer. The model fills the gaps:

- a table's header names may be unknown to the built-in Russian/English alias list;
- free-text lines may need brand, region or availability interpretation.

A deterministic mapping always wins where it exists. The model's plan is merged into it and
validated against the sheet before use. When the model is unavailable, every sheet still
parses through code; failed lines go to quarantine with a reason code.

## Canonical row

`CanonicalRow` (Pydantic v2) has `brand`, `model`, `ram_gb`, `storage_gb`, `color`, `sku`,
`price`, `currency`, `price_type` (`retail` / `wholesale` / `purchase` / `preorder`),
`region` (ISO 3166-1 alpha-2), `stock_qty`, `availability` (`in_stock` / `preorder`),
`delivery_date`, `raw_name` and `raw_payload`. It is the row shape intended for the
PostgreSQL catalogue tables; `raw_payload` keeps the source cells and row number.
A non-numeric stock cell such as `>5` keeps the meaning without inventing a number:
`stock_qty` stays empty and `availability` is `in_stock`; the original cell remains in
`raw_payload`.

A file never fails because of one row. Each bad row becomes a `QuarantineEntry` with its
sheet, row number, code and original cells. The codes are `name_missing`, `price_missing`,
`no_price`, `offer_unparsed`, `orphan_offer`, `invalid_row`, `llm_line_missing`,
`no_column_mapping` and `sheet_failed`.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `OPENROUTER_API_KEY` | — | provider key; without it the pipeline runs deterministically |
| `PRICE_PARSER_LLM_ENABLED` | `true` | disable all model calls |
| `PRICE_PARSER_MODELS` | DeepSeek Flash, GLM Flash, MiniMax Flash | comma-separated model chain |
| `PRICE_PARSER_BASE_URL` | `https://openrouter.ai/api/v1` | any OpenAI-compatible endpoint |
| `PRICE_PARSER_CACHE_DIR` | `.cache/price_parser` | fingerprint cache directory |
| `PRICE_PARSER_BATCH_SIZE` | `30` | free-text lines per model call |
| `PRICE_PARSER_TIMEOUT_SECONDS` | `60` | one HTTP call |
| `PRICE_PARSER_MAX_RETRIES` | `2` | retries on 429/5xx |
| `PRICE_PARSER_MAX_OUTPUT_TOKENS` | `4096` | answer budget |
| `PRICE_PARSER_REASONING_ENABLED` | `false` | DeepSeek reasoning eats the answer budget |

Provider replacement is a settings change: `OpenRouterClient` speaks the OpenAI-compatible
chat-completions protocol with `response_format: json_schema`. A provider that rejects JSON
Schema is retried once with `json_object`; a model that fails entirely falls through to the
next model in the chain.

## Cache

`structure_fingerprint` hashes the sheet width, column type distribution and header-like
rows, never the changing price cells. A column mapping is stored under
`<cache>/mappings/<sha256>.json`; the next upload from the same supplier with new prices
reuses it without a model call. Free-text batches are cached under `text/` by their content,
so a repeated download costs nothing. Cache writes are atomic (`Path.replace`).

## Use

```python
from pathlib import Path
from gorbusha.features.catalog.infrastructure.price_intake.build import build_price_intake

pipeline = build_price_intake()
try:
    result = await pipeline.parse_file(Path("prices/supplier.xlsx"))
    print(result.summary())
    for row in result.rows:
        ...
finally:
    await pipeline.aclose()
```

`FileResult.summary()` returns `parsed`, `quarantined`, `kinds`, `quarantine_codes`,
`llm_sheets` and `cache_hits`.

## Tests

```bash
cd backend
uv run pytest tests/features/catalog/test_price_intake_*.py -q
```

The suites cover primitive parsers, routing, all four real examples in `../prices`, the
fingerprint cache, the structured-output fallbacks and the deterministic fallback when the
model is down. Expected counts for the current examples: 543 offers in `Price - List`,
1 149 pre-orders, 5 084 catalogue rows (two price types per source row) and 116 stock lines;
7 source rows in the `.xls` workbook have no price and are quarantined.
