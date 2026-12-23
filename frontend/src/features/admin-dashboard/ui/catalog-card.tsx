import { Card } from "@/components/ui/card";
import { CATEGORY_LABELS } from "@/features/products/model/category-labels";
import { compactMoney, integer } from "@/features/store-portal/domain/format";

import type { EcosystemReport } from "../model/ecosystem-types";

/** The live catalogue: size, availability and what the shops can actually buy. */
export function CatalogCard({ report }: { report: EcosystemReport }) {
  const max = report.catalog.categories[0]?.count ?? 1;
  const cells = [
    { label: "В наличии", value: integer(report.catalog.inStock) },
    { label: "Без остатка", value: integer(report.catalog.outOfStock) },
    { label: "Нет данных", value: integer(report.catalog.noStockData) },
    { label: "Средняя цена", value: compactMoney(Math.round(report.catalog.averagePrice)) },
  ];

  return (
    <Card className="flex flex-col gap-4 p-5 shadow-xs">
      <div>
        <h2 className="font-medium text-sm">Каталог поставщиков</h2>
        <p className="text-muted-foreground text-xs">
          {integer(report.catalog.products)} товаров от {integer(report.catalog.suppliers)} поставщиков
        </p>
      </div>

      <dl className="grid grid-cols-2 gap-2 rounded-lg border bg-muted/30 p-3">
        {cells.map((cell) => (
          <div key={cell.label} className="flex flex-col gap-0.5">
            <dt className="text-muted-foreground text-xs">{cell.label}</dt>
            <dd className="font-medium text-sm tabular-nums">{cell.value}</dd>
          </div>
        ))}
      </dl>

      <div className="flex flex-col gap-2">
        <p className="text-muted-foreground text-xs">Категории</p>
        <ul className="flex flex-col gap-1.5">
          {report.catalog.categories.map((category) => {
            const ratio = category.count / max;
            return (
              <li key={category.key} className="flex items-center gap-2 text-sm">
                <span className="w-28 shrink-0 truncate text-muted-foreground">
                  {CATEGORY_LABELS[category.key as keyof typeof CATEGORY_LABELS]}
                </span>
                <span className="h-1.5 min-w-0 flex-1 overflow-hidden rounded-full bg-muted">
                  <span
                    className="block h-full rounded-full bg-foreground"
                    style={{ width: `${ratio * 100}%`, opacity: 0.2 + ratio * 0.65 }}
                  />
                </span>
                <span className="w-10 shrink-0 text-end text-xs tabular-nums">{integer(category.count)}</span>
              </li>
            );
          })}
        </ul>
      </div>
    </Card>
  );
}
