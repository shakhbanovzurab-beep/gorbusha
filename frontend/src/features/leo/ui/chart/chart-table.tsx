import { useLocale } from "use-intl";

import type { ChartSpec } from "../../domain/artifacts";
import { formatCategory } from "../../domain/chart-values";

/** Те же строки таблицей: каждое значение графика читается без наведения и без цвета. */
export function ChartTable({ spec, caption }: { readonly spec: ChartSpec; readonly caption: string }) {
  const locale = useLocale();
  const keys = [
    ...new Set(
      [spec.x, ...spec.series.map((series) => series.key), ...Object.values(spec.fields ?? {})].filter(
        (key): key is string => Boolean(key),
      ),
    ),
  ];
  const categoryKey = spec.x && keys.includes(spec.x) ? spec.x : null;
  const valueKeys = categoryKey ? keys.filter((key) => key !== categoryKey) : keys;
  const labels = new Map(spec.series.map((series) => [series.key, series.label]));
  return (
    <div className="max-h-64 overflow-auto rounded-md border">
      <table className="w-full text-xs">
        <caption className="sr-only">{caption}</caption>
        <thead className="sticky top-0 bg-background">
          <tr className="border-b">
            {categoryKey ? <td /> : null}
            {valueKeys.map((key) => (
              <th key={key} scope="col" className="px-2 py-1.5 text-end font-medium text-muted-foreground">
                {labels.get(key) ?? key}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {spec.rows.map((row, index) => {
            const category = formatCategory(locale, categoryKey ? row[categoryKey] : null);
            return (
              <tr
                key={`${index}-${keys.map((key) => String(row[key] ?? "")).join("|")}`}
                className="border-b last:border-0"
              >
                {categoryKey ? (
                  <th scope="row" className="max-w-40 truncate px-2 py-1.5 text-start font-normal" title={category}>
                    {category}
                  </th>
                ) : null}
                {valueKeys.map((key) => (
                  <td key={key} className="px-2 py-1.5 text-end tabular-nums">
                    {formatCategory(locale, row[key])}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
