# ADR 0096 — One price-list intake for suppliers and stores, finished by a model

- **Status:** accepted by the owner on 2026-12-12 ("upgrade the parser to an industrial level and
  make it smart with an LLM, so that whatever file is imported is parsed correctly; add its spend
  to «Расходы» as its own line"); amended by [ADR 0105](0105-price-intake-analyzes-every-sheet.md)
  (the model analyzes every sheet, code executes the plan and stays as fallback)..
- **Context documents:** [ARCHITECTURE.md](../design/ARCHITECTURE.md) §6, §11, §18.2;
  [ADR 0034](0034-platform-services-in-core.md) (models only through `core.ai`);
  [ADR 0092](0092-admin-ai-models.md) (Admin > AI models).

## Context

A supplier's price list was read by `catalog/price_intake`, a store's by a separate, simpler parser
in `inventory`. A review on 2026-12-12 against eight typical files found that both silently lost or
distorted data: `1,299.00` became 1.30 for a store; a sheet whose price column said «Цена опт» was
dropped whole when another sheet said «Цена»; the supplier got the retail price where a list had
both purchase and retail; «Наименование товара», «Кол-во» and «Остаток, шт» were not recognised; a
warehouse called «Рубин» was read as a rouble price; dollar prices were stored as roubles while the
market counts everything in roubles. The model path called OpenRouter with its own client: its
spend was not on the spend screen, the operator's model choice did not reach it, endpoints that
retain data could receive suppliers' lists, and its file cache wrote to a read-only disk.

## Decision

1. **One intake for every price list.** `catalog` owns it and publishes `PRICE_LIST_READER`
   (`catalog/contracts/price_lists.py`): any file in, offers out, each with every price its row
   states by meaning (purchase, wholesale, retail, pre-order, a bare price), in roubles. The store's
   import reads through it; the store's own parser is removed.
2. **Files.** XLSX, XLSM, XLSB, XLS, ODS; CSV, TSV and text with their delimiter and encoding
   (UTF-8, UTF-16, CP1251) found from the data; HTML tables (1C exports); PDF, DOCX, RTF and PPTX by
   their text, read by core's bounded document reader. A picture or a scan without text is refused
   with its own code (`image_file`, `no_text`), never a silent empty import.
3. **The code reads first, the model finishes.** Headers are read word by word; amounts in any
   locale (`1,299.00`, `1.299,00`, `12 990 ₽`, `$1,299`); a section row becomes the category of the
   rows under it; a stock-only row is kept. Then the model:
   - maps the columns of every table sheet once per structure (cached 90 days by a fingerprint);
     the plan that reads more of the sheet's rows wins, and a header's explicit price meaning is
     kept over the model's guess;
   - reads a free-text sheet line by line, and every row the code left in quarantine, a table row as
     `header: value` pairs and a line with the three lines above it, so a `🇮🇳 104500` line takes the
     product named above it;
   - is bounded per file (`PRICE_PARSER_MAX_MODEL_ROWS`, 4 000 rows by default), batched, a few
     batches at once; a failed batch keeps the code's reading or the row's quarantine reason.
4. **Model calls go through `CoreServices.ai`**, feature `catalog.price_import`, paid by the new
   platform account `price_import` with its own ceilings (`AI_PRICE_IMPORT_*`). Every call asks for
   a strict JSON schema and only zero-retention endpoints (`provider.zdr`, `data_collection: deny`,
   `require_parameters`). `ChatRequest` gains `response_schema` and `zero_retention` for this.
5. **The model is the operator's choice:** a platform role `price_import` on Admin > AI models,
   like the transcription model. Its default is GLM 5.3 Flash with DeepSeek V4 Flash as fallback:
   measured on 2026-12-12, GLM answered a batch in 1–3 s for $0.0002, DeepSeek reasoned through
   every answer for 20–35 s whatever effort it was asked for. Both have zero-retention endpoints.
6. **Prices kept.** A supplier's catalogue keeps the price it pays: purchase, else the bare «Цена»,
   else wholesale, else retail; a pre-order list its pre-order price. The bare price comes before
   wholesale because the owner's 1C export prints its higher cashless price as «Цена опт». A store
   keeps two: what it pays (the same order) and retail. Dollars and euros become roubles at the
   central bank's latest rate; an amount in a currency without a rate is reported
   (`currency_without_rate`), never guessed.
7. **A store's import runs in the background** on the bulk queue: `POST /v1/store/products/import`
   answers 202 with a job, `GET /v1/store/products/imports/{job_id}` its state; the job lives a day in
   Valkey. A request could not hold a model's work within the edge's 30 s.
8. **Spend.** «Расходы» shows «Импорт прайсов» as its own line; its calls are not counted again in
   the model rows.

## Consequences

- The owner's four example files read exactly as before (543, 1 149, 2 542 and 116 offers), plus
  the section and stock-only rows the old reader dropped.
- Without a model (`PRICE_PARSER_LLM_ENABLED=false`, or OpenRouter down) the intake is the
  deterministic reader alone; nothing fails because the model is away.
- The store's import API changed shape (a job instead of the summary); only the cabinet calls it.
