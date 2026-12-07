import { DashboardWidgetSettings } from "@/components/dashboard-widget-settings";

import { type DashboardWidgets, DEFAULT_WIDGETS } from "../model/dashboard-widgets";

const WIDGETS: { key: keyof DashboardWidgets; label: string }[] = [
  { key: "kpis", label: "Показатели" },
  { key: "stores", label: "Топ магазинов" },
  { key: "categories", label: "По категориям" },
  { key: "products", label: "Топ товаров" },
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
