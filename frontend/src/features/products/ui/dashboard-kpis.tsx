import { KpiCard, KpiDelta } from "@/components/kpi-card";

import type { DashboardWidgets } from "../model/dashboard-widgets";
import type { SupplierDashboard } from "../model/supplier-dashboard";

const COMPACT = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });
const INTEGER = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });

const compactRub = (value: number) => `${COMPACT.format(value)} ₽`;
const rub = (value: number) => `${INTEGER.format(value)} ₽`;

/** The operating numbers under the revenue chart, each switched by the widget picker. */
export function DashboardKpis({ data, widgets }: { data: SupplierDashboard; widgets: DashboardWidgets }) {
  const shown = [widgets.revenue, widgets.orders, widgets.average, widgets.buyers, widgets.catalogue, widgets.pending];
  if (!shown.some(Boolean)) return null;
  return (
    <div className="@container">
      <div className="grid grid-cols-2 gap-2 sm:gap-4 @4xl:grid-cols-3">
        {widgets.revenue ? (
          <KpiCard
            label="Выручка"
            value={compactRub(data.report.total)}
            note={<KpiDelta value={data.report.delta} />}
          />
        ) : null}
        {widgets.orders ? (
          <KpiCard label="Заказы" value={INTEGER.format(data.orders)} note={<KpiDelta value={data.ordersDelta} />} />
        ) : null}
        {widgets.average ? (
          <KpiCard
            label="Средний чек"
            value={rub(data.averageOrder)}
            note={<KpiDelta value={data.averageOrderDelta} />}
          />
        ) : null}
        {widgets.buyers ? (
          <KpiCard
            label="Покупатели"
            value={INTEGER.format(data.buyers)}
            note={<KpiDelta value={data.buyersDelta} />}
          />
        ) : null}
        {widgets.catalogue ? (
          <KpiCard
            label="Товаров в каталоге"
            value={INTEGER.format(data.activeProducts)}
            note={<span className="text-muted-foreground text-sm">Активных позиций</span>}
          />
        ) : null}
        {widgets.pending ? (
          <KpiCard
            label="Ожидают обработки"
            value={INTEGER.format(data.pendingOrders)}
            note={<span className="text-muted-foreground text-sm">Новых заказов</span>}
            accent
          />
        ) : null}
      </div>
    </div>
  );
}
