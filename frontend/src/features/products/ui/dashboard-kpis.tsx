import { cn } from "cn";
import { ArrowDownRight, ArrowUpRight } from "lucide-react";

import { Card } from "@/components/ui/card";

import type { DashboardWidgets } from "../model/dashboard-widgets";
import type { SupplierDashboard } from "../model/supplier-dashboard";

const COMPACT = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });
const INTEGER = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
const PERCENT = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 });

const compactRub = (value: number) => `${COMPACT.format(value)} ₽`;
const rub = (value: number) => `${INTEGER.format(value)} ₽`;
const percent = (value: number | null) => {
  if (value === null) return "—";
  return `${value > 0 ? "+" : ""}${PERCENT.format(value)}%`;
};

function Delta({ value }: { value: number | null }) {
  if (value === null) return <span className="text-muted-foreground text-xs">{percent(value)}</span>;
  const positive = value >= 0;
  const Icon = positive ? ArrowUpRight : ArrowDownRight;
  return (
    <span
      className={cn(
        "flex items-center gap-0.5 font-medium text-sm",
        positive ? "text-emerald-600 dark:text-emerald-400" : "text-destructive",
      )}
    >
      <Icon className="size-4" aria-hidden="true" />
      {percent(value)}
    </span>
  );
}

function KpiCard({
  label,
  value,
  note,
  accent,
}: {
  label: string;
  value: string;
  note: React.ReactNode;
  accent?: boolean;
}) {
  return (
    <Card className="gap-1.5 p-5 shadow-xs">
      <p className="text-muted-foreground text-sm">{label}</p>
      <p
        className={cn(
          "font-semibold text-3xl tabular-nums tracking-tight",
          accent && "text-orange-500 dark:text-orange-400",
        )}
      >
        {value}
      </p>
      <div className="min-h-5">{note}</div>
    </Card>
  );
}

/** The operating numbers under the revenue chart, each switched by the widget picker. */
export function DashboardKpis({ data, widgets }: { data: SupplierDashboard; widgets: DashboardWidgets }) {
  const shown = [widgets.revenue, widgets.orders, widgets.average, widgets.buyers, widgets.catalogue, widgets.pending];
  if (!shown.some(Boolean)) return null;
  return (
    <div className="grid gap-4 [grid-template-columns:repeat(auto-fit,minmax(18rem,1fr))]">
      {widgets.revenue ? (
        <KpiCard label="Выручка" value={compactRub(data.report.total)} note={<Delta value={data.report.delta} />} />
      ) : null}
      {widgets.orders ? (
        <KpiCard label="Заказы" value={INTEGER.format(data.orders)} note={<Delta value={data.ordersDelta} />} />
      ) : null}
      {widgets.average ? (
        <KpiCard label="Средний чек" value={rub(data.averageOrder)} note={<Delta value={data.averageOrderDelta} />} />
      ) : null}
      {widgets.buyers ? (
        <KpiCard label="Покупатели" value={INTEGER.format(data.buyers)} note={<Delta value={data.buyersDelta} />} />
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
  );
}
