import { Card } from "@/components/ui/card";
import { storeOrderSupplierLabel, storeOrderTotal } from "@/features/store-orders/domain/order";
import { StoreOrderStatusBadge } from "@/features/store-orders/ui/order-badges";
import { moment, money } from "@/features/store-portal/domain/format";
import { Link } from "@/lib/navigation";

import type { DashboardReport } from "../model/report";

/** The newest purchase orders, with the same statuses as the orders page. */
export function RecentOrders({ report }: { report: DashboardReport }) {
  return (
    <Card className="flex flex-col gap-4 p-5 shadow-xs">
      <div className="flex items-center justify-between gap-3">
        <h2 className="font-medium text-sm">Последние заказы</h2>
        <Link href="/store/orders" className="text-muted-foreground text-xs hover:text-foreground">
          Все заказы
        </Link>
      </div>
      {report.recent.length === 0 ? (
        <p className="text-muted-foreground text-sm">Заказов ещё нет.</p>
      ) : (
        <ul className="flex flex-col divide-y">
          {report.recent.map((order) => (
            <li key={order.id} className="flex items-center justify-between gap-3 py-2.5">
              <div className="min-w-0">
                <p className="truncate font-medium text-sm">
                  <span className="tabular-nums">{order.number}</span> · {storeOrderSupplierLabel(order)}
                </p>
                <p className="truncate text-muted-foreground text-xs">
                  {moment(order.createdAt)} · {money(storeOrderTotal(order))}
                </p>
              </div>
              <div className="flex shrink-0 flex-col items-end gap-1">
                <StoreOrderStatusBadge status={order.status} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
