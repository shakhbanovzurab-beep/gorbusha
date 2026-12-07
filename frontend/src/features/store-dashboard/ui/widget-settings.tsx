import { DashboardWidgetSettings } from "@/components/dashboard-widget-settings";

import { DEFAULT_STORE_WIDGETS, type StoreWidgets } from "../model/widgets";

const WIDGETS: { key: keyof StoreWidgets; label: string }[] = [
  { key: "chart", label: "График выручки и прибыли" },
  { key: "kpis", label: "Показатели" },
  { key: "products", label: "Топ-10 товаров" },
  { key: "brands", label: "Бренды" },
  { key: "suppliers", label: "Закупки у поставщиков" },
];

/** Chooses which cards the shop dashboard shows; the choice is kept in this browser. */
export function StoreWidgetSettings({
  widgets,
  onChange,
}: {
  widgets: StoreWidgets;
  onChange: (widgets: StoreWidgets) => void;
}) {
  return (
    <DashboardWidgetSettings
      idPrefix="store-dashboard-widget"
      options={WIDGETS}
      widgets={widgets}
      onChange={onChange}
      onReset={() => onChange(DEFAULT_STORE_WIDGETS)}
    />
  );
}
