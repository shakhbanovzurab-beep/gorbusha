import { Plus } from "lucide-react";

import { Toolbar, ToolbarSearch, ToolbarStrip } from "@/components/toolbar";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import { SALE_PERIODS, type SaleFilters, type SalePeriod } from "../domain/sale";

/** Поиск по продажам, ручная запись и период над таблицей. */
export function SalesToolbar({
  filters,
  onChange,
  onAdd,
}: {
  filters: SaleFilters;
  onChange: (filters: SaleFilters) => void;
  onAdd: () => void;
}) {
  return (
    <Toolbar>
      <ToolbarSearch
        value={filters.query}
        onChange={(query) => onChange({ ...filters, query })}
        label="Номер, покупатель или товар"
      />

      <ToolbarStrip>
        <Select
          value={String(filters.period)}
          onValueChange={(value) => onChange({ ...filters, period: Number(value) as SalePeriod })}
        >
          <SelectTrigger className="w-36" aria-label="Период">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {SALE_PERIODS.map((period) => (
              <SelectItem key={period.value} value={String(period.value)}>
                {period.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </ToolbarStrip>

      <Button type="button" onClick={onAdd}>
        <Plus />
        Добавить<span className="max-md:sr-only"> продажу</span>
      </Button>
    </Toolbar>
  );
}
