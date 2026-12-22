import { SlidersHorizontal } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

/** The dashboard widget picker; the page owns the typed choices and their storage. */
export function DashboardWidgetSettings<K extends string>({
  idPrefix,
  options,
  widgets,
  onChange,
  onReset,
}: {
  idPrefix: string;
  options: readonly { key: K; label: string }[];
  widgets: Record<K, boolean>;
  onChange: (widgets: Record<K, boolean>) => void;
  onReset: () => void;
}) {
  const toggle = (key: K, checked: boolean) => {
    const next = { ...widgets };
    next[key] = checked;
    onChange(next);
  };

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button type="button" variant="outline">
          <SlidersHorizontal />
          <span className="max-sm:sr-only">Виджеты</span>
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-64 p-4">
        <div className="flex flex-col gap-3">
          <p className="font-medium text-sm">Показать на дашборде</p>
          <div className="flex flex-col gap-2">
            {options.map((widget) => (
              <div key={widget.key} className="flex items-center gap-2 text-sm">
                <Checkbox
                  id={`${idPrefix}-${widget.key}`}
                  checked={widgets[widget.key]}
                  onCheckedChange={(checked) => toggle(widget.key, checked === true)}
                />
                <label htmlFor={`${idPrefix}-${widget.key}`}>{widget.label}</label>
              </div>
            ))}
          </div>
          <Button type="button" variant="ghost" size="sm" onClick={onReset}>
            Сбросить
          </Button>
        </div>
      </PopoverContent>
    </Popover>
  );
}
