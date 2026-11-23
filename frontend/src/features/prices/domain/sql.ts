/** Columns the SQL console exposes over the built catalogue; the server owns the same list. */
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
  select_expected: "Запрос должен начинаться с SELECT.",
  from_expected: "После списка колонок нужно FROM products.",
  products_only: "Доступна только таблица products.",
  by_expected: "После ORDER нужно BY.",
  order_column_expected: "Укажите колонку для сортировки.",
  limit_number: "После LIMIT нужно число.",
  limit_range: "LIMIT должен быть от 1 до 1000.",
  column_unknown:
    "Неизвестная колонка. Доступны: name, brand, category, best_price, best_supplier, country, offers_count, stock, markup, sale_price, margin, updated_at.",
  operator_expected: "После колонки нужен оператор: =, !=, <, <=, >, >= или LIKE.",
  value_expected: "После оператора нужно значение.",
  text_value_expected: "Текстовое значение пишется в кавычках: 'Apple'.",
  date_value_expected: "Дата пишется в формате ISO: '2026-01-31'.",
  number_value_expected: "Для этой колонки нужно число.",
  token_unexpected: "Не удалось разобрать запрос: лишний фрагмент.",
  trailing_text: "После запроса остался лишний текст.",
  query_failed: "Запрос не выполнился. Проверьте колонки и значения.",
};

export function sqlErrorMessage(code: string): string {
  return REFUSALS[code] ?? `Запрос отклонён: ${code}.`;
}
