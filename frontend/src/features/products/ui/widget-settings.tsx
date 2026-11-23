import { SlidersHorizontal } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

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
    <Popover>
      <PopoverTrigger asChild>
        <Button type="button" variant="outline">
          <SlidersHorizontal />
          Виджеты
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-64 p-4">
        <div className="flex flex-col gap-3">
          <p className="font-medium text-sm">Показать на дашборде</p>
          <div className="flex flex-col gap-2">
            {WIDGETS.map((widget) => (
              <div key={widget.key} className="flex items-center gap-2 text-sm">
                <Checkbox
                  id={`dashboard-widget-${widget.key}`}
                  checked={widgets[widget.key]}
                  onCheckedChange={(checked) => onChange({ ...widgets, [widget.key]: checked === true })}
                />
                <label htmlFor={`dashboard-widget-${widget.key}`}>{widget.label}</label>
              </div>
            ))}
          </div>
          <Button type="button" variant="ghost" size="sm" onClick={() => onChange(DEFAULT_WIDGETS)}>
            Сбросить
          </Button>
        </div>
      </PopoverContent>
    </Popover>
  );
}
