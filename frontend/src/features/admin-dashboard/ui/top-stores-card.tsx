import { Card } from "@/components/ui/card";
import { compactMoney, integer } from "@/features/store-portal/domain/format";
import { Link } from "@/lib/navigation";

import type { EcosystemReport } from "../model/ecosystem-types";

/** The shops that bring the most orders and revenue this month. */
export function TopStoresCard({ report }: { report: EcosystemReport }) {
  const max = report.topStores[0]?.revenue ?? 0;
  return (
    <Card className="flex flex-col gap-4 p-5 shadow-xs">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h2 className="font-medium text-sm">Топ магазинов</h2>
          <p className="text-muted-foreground text-xs">По обороту за месяц</p>
        </div>
        <Link
          href="/admin/users?kind=store"
          className="-my-3 shrink-0 py-3 text-muted-foreground text-xs hover:text-foreground"
        >
          Все магазины
        </Link>
      </div>
      <ul className="flex flex-col gap-3">
        {report.topStores.map((store) => {
          const ratio = max > 0 ? store.revenue / max : 0;
          return (
            <li key={store.id} className="flex flex-col gap-1.5">
              <div className="flex items-baseline justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate font-medium text-sm">{store.name}</p>
                  <p className="truncate text-muted-foreground text-xs">
                    {store.city || "—"} · {store.status === "active" ? "активен" : store.status}
                  </p>
                </div>
                <div className="shrink-0 text-end">
                  <p className="font-medium text-sm tabular-nums">{compactMoney(store.revenue)}</p>
                  <p className="text-muted-foreground text-xs">{integer(store.orders)} заказов</p>
                </div>
              </div>
              <span className="h-2 overflow-hidden rounded-full bg-muted">
                <span
                  className="block h-full rounded-full bg-foreground"
                  style={{ width: `${ratio * 100}%`, opacity: 0.2 + ratio * 0.65 }}
                />
              </span>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
