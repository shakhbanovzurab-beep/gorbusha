import { DashboardWidgetSettings } from "@/components/dashboard-widget-settings";

import { type DashboardWidgets, DEFAULT_WIDGETS } from "../model/dashboard-widgets";

const WIDGETS: { key: keyof DashboardWidgets; label: string }[] = [
  { key: "revenue", label: "Выручка" },
  { key: "orders", label: "Заказы" },
  { key: "average", label: "Средний чек" },
  { key: "buyers", label: "Покупатели" },
  { key: "catalogue", label: "Товаров в каталоге" },
  { key: "pending", label: "Ожидают обработки" },
  { key: "products", label: "Топ-10 товаров" },
  { key: "brands", label: "Бренды" },
  { key: "stores", label: "Топ магазинов" },
];

/** Chooses which revenue widgets are shown; the choice is kept in this browser. */
export function WidgetSettings({
  widgets,
  onChange,
}: {
  widgets: DashboardWidgets;
  onChange: (widgets: DashboardWidgets) => void;
}) {
  return (
    <DashboardWidgetSettings
      idPrefix="dashboard-widget"
      options={WIDGETS}
      widgets={widgets}
      onChange={onChange}
      onReset={() => onChange(DEFAULT_WIDGETS)}
    />
  );
}
