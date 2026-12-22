import { KpiCard, KpiDelta } from "@/components/kpi-card";

import type { DashboardReport } from "../model/report";

const COMPACT = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });
const INTEGER = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
const compactRub = (value: number) => `${COMPACT.format(value)} ₽`;

/** The six numbers under the revenue and profit chart. */
export function StoreDashboardKpis({ report }: { report: DashboardReport }) {
  return (
    <div className="@container">
      <div className="grid grid-cols-2 gap-2 sm:gap-4 @4xl:grid-cols-3">
        <KpiCard label="Выручка" value={compactRub(report.revenue)} note={<KpiDelta value={report.revenueDelta} />} />
        <KpiCard label="Прибыль" value={compactRub(report.profit)} note={<KpiDelta value={report.profitDelta} />} />
        <KpiCard label="Продажи" value={INTEGER.format(report.sales)} note={<KpiDelta value={report.salesDelta} />} />
        <KpiCard
          label="Закупки"
          value={compactRub(report.spend)}
          note={
            <span className="text-muted-foreground text-sm">
              {INTEGER.format(report.purchasedUnits)} шт. · За выбранный период
            </span>
          }
        />
        <KpiCard
          label="Товаров в наличии"
          value={INTEGER.format(report.activeProducts)}
          note={<span className="text-muted-foreground text-sm">Позиций в «Моих товарах»</span>}
        />
        <KpiCard
          label="Ожидают поставки"
          value={INTEGER.format(report.pendingPositions)}
          note={<span className="text-muted-foreground text-sm">Позиций в заказах</span>}
          accent
        />
      </div>
    </div>
  );
}
