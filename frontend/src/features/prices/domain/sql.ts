/** The columns of the `products` view; the catalogue tables themselves are described by CATALOG_SCHEMA. */
export const SQL_COLUMNS = [
  "name",
  "brand",
  "category",
  "best_price",
  "best_supplier",
  "country",
  "offers_count",
  "stock",
  "markup",
  "sale_price",
  "margin",
  "updated_at",
] as const;

export type SqlColumnName = (typeof SQL_COLUMNS)[number];
export type SqlRow = Record<string, string | number | null>;

export interface SqlResult {
  columns: string[];
  rows: SqlRow[];
  error: string | null;
  /** Milliseconds the server spent on the statement. */
  ms: number;
}

const REFUSALS: Record<string, string> = {
  statement_too_long: "Запрос слишком длинный.",
  statement_not_allowed: "Можно выполнить один SELECT, WITH, INSERT, UPDATE, DELETE или TRUNCATE.",
  select_expected: "Запрос должен начинаться с SELECT (или WITH).",
  multiple_statements: "В одном запросе можно выполнить только одно утверждение.",
  comments_not_allowed: "Комментарии в запросе не поддерживаются.",
  quoted_identifier_not_allowed: "Имена таблиц и колонок в кавычках не поддерживаются.",
  keyword_not_allowed:
    "Создание, изменение и удаление таблиц, переименование и изменение схемы запрещены.",
  function_not_allowed: "Эта функция запрещена в SQL-консоли.",
  schema_not_allowed: "Системные схемы недоступны.",
  table_not_allowed:
    "Доступны таблицы каталога: products, catalog_products, catalog_product_aliases, product_offers, vendors, price_lists, price_list_imports, markup_rules, markup_overrides, market_listings, catalog_views, catalog_exports, catalog_automation, catalog_runs и analytics_catalog_health.",
  token_unexpected: "Не удалось разобрать запрос: проверьте кавычки и знаки.",
  query_failed: "Запрос не выполнился. Проверьте таблицы, колонки и значения.",
};

export function sqlErrorMessage(code: string): string {
  return REFUSALS[code] ?? `Запрос отклонён: ${code}.`;
}
