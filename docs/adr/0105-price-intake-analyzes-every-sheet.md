# ADR 0105 — The price intake analyzes every sheet with the model

- **Status:** accepted by the owner on 2026-12-19.
- **Context documents:** [ADR 0096](0096-one-price-intake-with-a-model.md),
  [domain/price_intake/README.md](../../backend/src/gorbusha/features/catalog/domain/price_intake/README.md).

## Context

The intake of ADR 0096 had deterministic routing first and sent a sheet to the model only
where code was unsure: table sheets were mapped by the model, while block sheets were parsed
only by code and the model repaired quarantined rows. Real supplier workbooks are chaotic:
merged heading rows repeat their value in every cell, a barcode may be numeric or
alphanumeric, a sheet may hold one product or thousands, and each supplier invents a new
shape. A deterministic block parser misread numeric barcodes as product names in a workbook
like `Price - List 19.12.26.xlsx` without leaving any row in quarantine, so the model never
saw the error.

## Decision

1. **Every sheet is analyzed by the model by default.** `LlmSheetMapper` receives one sheet
   at a time and returns a `SheetPlan`: layout `table`, `blocks` or `text`, the product and
   offer column mapping, price columns with meaning and currency, `name_from_above`,
   `sheet_brand`, `sheet_category` and the default currency. The plan is cached for 90 days
   by the sheet structure and prompt version; repeated uploads of the same structure make no
   new model call.
2. **The prompt carries the target database schema.** The model knows the canonical product
   fields (name, brand, category, storage, color) and offer fields (SKU/barcode, prices by
   meaning, currency, stock, availability, delivery date, region/country, supplier). The
   brand comes from the sheet name, a mapped column or the model's reading and is prefixed
   to the product name when the supplier's heading omits it (`A075 F/DS 4+ 64Gb Black` on a
   Samsung sheet becomes `Samsung A075 F/DS 4+ 64Gb Black`). A field whose meaning or value
   is not unambiguous is returned as null or omitted; unknown columns are never forced into
   the schema.
3. **The plan is the unified transformation.** `table` plans are executed by `parse_table`,
   `blocks` plans by `parse_planned_blocks` (offer rows by mapped columns, names from heading
   rows above), `text` plans hand the whole sheet to the line extractor against the same
   schema. Rows the executor leaves in quarantine go back to the model in batches with their
   rows context; line extraction also carries the target schema and ignores unclear fields.
4. **The deterministic path stays as fallback and safety net.** Without a model, an outage,
   or an invalid plan, `classify_sheet`/`parse_blocks`/`parse_table`/`parse_text_sheet` still
   parse the file. The deterministic block parser also recognises numeric barcodes as SKUs
   instead of product names and treats merged-cell duplicates as one value.
5. **Cost and risks stay bounded.** Sheet analysis uses a sample of first rows; extraction
   keeps `PRICE_PARSER_MAX_MODEL_ROWS`, batch and concurrency limits; model calls still go
   through `CoreServices.ai`, zero-retention endpoints and the `price_import` spend line.

## Consequences

- Any incoming sheet, including a previously unseen layout, gets a model-derived mapping
  before parsing; a chaotic sheet the model cannot map is handed to the line extractor
  instead of being misread by a template-specific heuristic.
- A deterministic block parser bug no longer hides rows from the model, because the model
  analyzes the layout first; code remains the deterministic fallback for outages.
- Both `/app` (supplier catalogue) and `/store` (store price-list import) get the behavior
  automatically through `PRICE_LIST_READER`.
