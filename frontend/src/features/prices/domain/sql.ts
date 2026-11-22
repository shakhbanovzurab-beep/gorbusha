/** Columns the SQL console exposes over the built catalogue. */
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
export type SqlRow = Record<SqlColumnName, string | number | null>;

export interface SqlResult {
  columns: string[];
  rows: SqlRow[];
  error: string | null;
  /** Milliseconds the demo query took; the whole run is in memory. */
  ms: number;
}

const OPERATORS = /^(=|!=|<>|>=|<=|>|<|like)$/i;

const valueOf = (raw: string): string | number | null => {
  const text = raw.trim();
  if (/^null$/i.test(text)) return null;
  if ((text.startsWith("'") && text.endsWith("'")) || (text.startsWith('"') && text.endsWith('"')))
    return text.slice(1, -1);
  const number = Number(text);
  return Number.isNaN(number) ? text : number;
};

const compare = (left: string | number | null, operator: string, right: string | number | null): boolean => {
  if (operator.toLowerCase() === "like") {
    const pattern = String(right ?? "")
      .replace(/[.*+?^${}()|[\]\\]/g, "\\$&")
      .replaceAll("%", ".*")
      .replaceAll("_", ".");
    return new RegExp(`^${pattern}$`, "i").test(String(left ?? ""));
  }
  if (left === null || right === null) {
    if (operator === "=") return left === right;
    if (operator === "!=" || operator === "<>") return left !== right;
    return false;
  }
  const bothNumbers = typeof left === "number" && typeof right === "number";
  switch (operator) {
    case "=":
      return bothNumbers ? left === right : String(left) === String(right);
    case "!=":
    case "<>":
      return bothNumbers ? left !== right : String(left) !== String(right);
    case ">":
      return bothNumbers ? left > right : String(left).localeCompare(String(right)) > 0;
    case ">=":
      return bothNumbers ? left >= right : String(left).localeCompare(String(right)) >= 0;
    case "<":
      return bothNumbers ? left < right : String(left).localeCompare(String(right)) < 0;
    case "<=":
      return bothNumbers ? left <= right : String(left).localeCompare(String(right)) <= 0;
    default:
      return false;
  }
};

const fail = (message: string, started: number): SqlResult => ({
  columns: [],
  rows: [],
  error: message,
  ms: Math.round(performance.now() - started),
});

/** A deliberately small PostgreSQL-flavoured SELECT over one table: WHERE, AND, ORDER BY, LIMIT. */
export function runSql(query: string, source: SqlRow[]): SqlResult {
  const started = performance.now();
  const text = query.trim().replace(/;$/, "");
  const match = text.match(
    /^select\s+(.+?)\s+from\s+products(?:\s+where\s+(.+?))?(?:\s+order\s+by\s+([a-z_]+)(?:\s+(asc|desc))?)?(?:\s+limit\s+(\d+))?$/is,
  );
  if (!match)
    return fail(
      "Не удалось разобрать запрос. Поддерживаются SELECT … FROM products с WHERE, ORDER BY и LIMIT.",
      started,
    );

  const [, select, where, orderBy, direction, limit] = match;
  const columns =
    select.trim() === "*"
      ? [...SQL_COLUMNS]
      : select
          .split(",")
          .map((column) => column.trim().toLowerCase())
          .filter(Boolean);
  const unknown = columns.find((column) => !SQL_COLUMNS.includes(column as SqlColumnName));
  if (unknown) return fail(`Неизвестная колонка «${unknown}». Доступны: ${SQL_COLUMNS.join(", ")}.`, started);

  const conditions = where
    ? where.split(/\s+and\s+/i).map((condition) => {
        const parsed = condition.trim().match(/^([a-z_]+)\s*(=|!=|<>|>=|<=|>|<|like)\s*(.+)$/i);
        if (!parsed) return null;
        const [, column, rawOperator, rawValue] = parsed;
        const operator = rawOperator.toUpperCase() === "LIKE" ? "like" : rawOperator;
        if (!SQL_COLUMNS.includes(column as SqlColumnName) || !OPERATORS.test(rawOperator)) return null;
        return { column: column as SqlColumnName, operator, value: valueOf(rawValue) };
      })
    : [];
  if (conditions.some((condition) => condition === null))
    return fail("Не удалось разобрать условие WHERE. Пример: best_price < 50000 AND brand = 'Apple'.", started);

  let rows = source.filter((row) =>
    conditions.every((condition) => condition && compare(row[condition.column], condition.operator, condition.value)),
  );

  if (orderBy) {
    if (!SQL_COLUMNS.includes(orderBy as SqlColumnName)) return fail(`Неизвестная колонка «${orderBy}».`, started);
    const sign = direction?.toLowerCase() === "desc" ? -1 : 1;
    rows = rows.toSorted((left, right) => {
      const a = left[orderBy as SqlColumnName];
      const b = right[orderBy as SqlColumnName];
      if (a === null) return 1;
      if (b === null) return -1;
      if (typeof a === "number" && typeof b === "number") return (a - b) * sign;
      return String(a).localeCompare(String(b)) * sign;
    });
  }

  const limited = limit ? rows.slice(0, Number(limit)) : rows;
  return {
    columns,
    rows: limited.map(
      (row) => Object.fromEntries(columns.map((column) => [column, row[column as SqlColumnName]])) as SqlRow,
    ),
    error: null,
    ms: Math.round(performance.now() - started),
  };
}
