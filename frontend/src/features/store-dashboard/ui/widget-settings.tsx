import { DashboardWidgetSettings } from "@/components/dashboard-widget-settings";

import { DEFAULT_STORE_WIDGETS, type StoreWidgets } from "../model/widgets";

const WIDGETS: { key: keyof StoreWidgets; label: string }[] = [
  { key: "spend", label: "Закупки" },
  { key: "stats", label: "Показатели" },
  { key: "top_suppliers", label: "Топ поставщиков" },
  { key: "store_categories", label: "Категории каталога" },
  { key: "attention", label: "Требует внимания" },
  { key: "recent", label: "Последние заказы" },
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
