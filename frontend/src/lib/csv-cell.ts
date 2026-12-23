/** Ячейка, начатая этими знаками, для Excel — формула; числу и телефону знак впереди нужен. */
const FORMULA = /^[=+\-@\t\r]/;
const NUMERIC = /^[+-]?[\d\s().,-]+$/;

/**
 * Одна ячейка CSV. Имена компаний и товаров вводят другие участники площадки, поэтому
 * текст, похожий на формулу, получает апостроф: таблица покажет его, а не вычислит.
 */
export function csvCell(value: string | number | null): string {
  if (value === null) return "";
  const text = String(value);
  const safe = typeof value === "string" && FORMULA.test(text) && !NUMERIC.test(text) ? `'${text}` : text;
  return /[",\n\r;]/.test(safe) ? `"${safe.replaceAll('"', '""')}"` : safe;
}
