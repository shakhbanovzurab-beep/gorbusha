import { SlidersHorizontal } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

import { type DashboardWidgets, DEFAULT_WIDGETS } from "../model/dashboard-widgets";

const WIDGETS: { key: keyof DashboardWidgets; label: string }[] = [
  { key: "kpis", label: "Показатели" },
  { key: "employees", label: "По сотрудникам" },
  { key: "departments", label: "По отделам" },
  { key: "directions", label: "По направлениям" },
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
              <label key={widget.key} className="flex items-center gap-2 text-sm">
                <Checkbox
                  checked={widgets[widget.key]}
                  onCheckedChange={(checked) => onChange({ ...widgets, [widget.key]: checked === true })}
                />
                {widget.label}
              </label>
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
