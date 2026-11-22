import { Star } from "lucide-react";

import { Card } from "@/components/ui/card";
import { compactMoney, integer } from "@/features/store-portal/domain/format";
import { Link } from "@/lib/navigation";

import type { EcosystemReport } from "../model/ecosystem-types";

/** The partners behind the catalogue and the shop purchases in the chosen window. */
export function TopSuppliersCard({ report }: { report: EcosystemReport }) {
  const max = Math.max(...report.topSuppliers.map((supplier) => supplier.amount), 1);
  return (
    <Card className="flex flex-col gap-4 p-5 shadow-xs">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h2 className="font-medium text-sm">Топ поставщиков</h2>
          <p className="text-muted-foreground text-xs">Закупки и наполнение каталога</p>
        </div>
        <Link href="/admin/users?kind=supplier" className="text-muted-foreground text-xs hover:text-foreground">
          Все поставщики
        </Link>
      </div>
      <ul className="flex flex-col gap-3">
        {report.topSuppliers.map((supplier) => {
          const ratio = supplier.amount / max;
          return (
            <li key={supplier.id} className="flex flex-col gap-1.5">
              <div className="flex items-baseline justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate font-medium text-sm">{supplier.name}</p>
                  <p className="flex flex-wrap items-center gap-x-2 text-muted-foreground text-xs">
                    <span>{supplier.city}</span>
                    <span className="inline-flex items-center gap-0.5">
                      <Star className="size-3 fill-amber-400 text-amber-400" aria-hidden="true" />
                      {supplier.rating.toFixed(1)}
                    </span>
                    <span>{supplier.deliveryDays} дн.</span>
                  </p>
                </div>
                <div className="shrink-0 text-end">
                  <p className="font-medium text-sm tabular-nums">
                    {supplier.amount > 0 ? compactMoney(supplier.amount) : "—"}
                  </p>
                  <p className="text-muted-foreground text-xs">
                    {integer(supplier.products)} товаров · {integer(supplier.orders)} заказов
                  </p>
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
