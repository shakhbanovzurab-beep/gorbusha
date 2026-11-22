import { Card } from "@/components/ui/card";
import { CATEGORY_LABELS } from "@/features/products/ui/format";
import { integer } from "@/features/store-portal/domain/format";
import { Link } from "@/lib/navigation";

import type { DashboardReport } from "../model/report";

/** What the market offers the shop, by category. */
export function CategoryCard({ report }: { report: DashboardReport }) {
  const rows = report.categories.slice(0, 6);
  const max = rows[0]?.count ?? 0;

  return (
    <Card className="flex flex-col gap-4 p-5 shadow-xs">
      <div className="flex items-center justify-between gap-3">
        <h2 className="font-medium text-sm">Категории каталога</h2>
        <Link href="/store/products" className="text-muted-foreground text-xs hover:text-foreground">
          В каталог
        </Link>
      </div>
      {rows.length === 0 ? (
        <p className="text-muted-foreground text-sm">Поставщики ещё не загрузили товары.</p>
      ) : (
        <ul className="flex flex-1 flex-col gap-2.5">
          {rows.map((row) => {
            const ratio = max > 0 ? row.count / max : 0;
            return (
              <li key={row.key} className="flex items-center gap-3 py-0.5 text-sm">
                <span className="w-28 shrink-0 truncate text-muted-foreground">
                  {CATEGORY_LABELS[row.key as keyof typeof CATEGORY_LABELS]}
                </span>
                <span className="h-2 min-w-0 flex-1 overflow-hidden rounded-full bg-muted">
                  <span
                    className="block h-full rounded-full bg-foreground"
                    style={{ width: `${ratio * 100}%`, opacity: 0.18 + 0.65 * ratio }}
                  />
                </span>
                <span className="w-12 shrink-0 text-end text-xs tabular-nums">{integer(row.count)}</span>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
