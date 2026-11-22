import { Card } from "@/components/ui/card";
import { compactMoney, integer } from "@/features/store-portal/domain/format";
import { Link } from "@/lib/navigation";

import type { DashboardReport } from "../model/report";

/** The partners the shop buys from most, by the value of its orders. */
export function TopSuppliers({ report }: { report: DashboardReport }) {
  const max = report.topSuppliers[0]?.amount ?? 0;

  return (
    <Card className="flex flex-col gap-4 p-5 shadow-xs">
      <div className="flex items-center justify-between gap-3">
        <h2 className="font-medium text-sm">Топ поставщиков</h2>
        <Link href="/store/suppliers" className="text-muted-foreground text-xs hover:text-foreground">
          Все поставщики
        </Link>
      </div>
      {report.topSuppliers.length === 0 ? (
        <p className="text-muted-foreground text-sm">Пока нет заказов у поставщиков.</p>
      ) : (
        <ul className="flex flex-1 flex-col gap-3">
          {report.topSuppliers.map((supplier) => {
            const ratio = max > 0 ? supplier.amount / max : 0;
            return (
              <li key={supplier.name} className="flex flex-col gap-1.5">
                <div className="flex items-baseline justify-between gap-3 text-sm">
                  <span className="truncate font-medium">{supplier.name}</span>
                  <span className="shrink-0 text-muted-foreground text-xs tabular-nums">
                    {compactMoney(supplier.amount)}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="h-2 flex-1 overflow-hidden rounded-full bg-muted">
                    <span
                      className="block h-full rounded-full bg-foreground"
                      style={{ width: `${ratio * 100}%`, opacity: 0.25 + 0.6 * ratio }}
                    />
                  </span>
                  <span className="w-16 shrink-0 text-end text-muted-foreground text-xs tabular-nums">
                    {integer(supplier.orders)} зак.
                  </span>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
