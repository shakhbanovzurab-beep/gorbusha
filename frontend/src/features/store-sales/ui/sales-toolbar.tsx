import { Plus } from "lucide-react";

import { Toolbar, ToolbarSearch } from "@/components/toolbar";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import { SALE_PERIODS, type SaleFilters, type SalePeriod } from "../domain/sale";

/** Поиск по продажам, период и ручная запись над таблицей. На телефоне кнопка занимает вторую строку целиком. */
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

      <Select
        value={String(filters.period)}
        onValueChange={(value) => onChange({ ...filters, period: Number(value) as SalePeriod })}
      >
        <SelectTrigger className="w-36 shrink-0" aria-label="Период">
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

      <Button type="button" className="max-md:w-full" onClick={onAdd}>
        <Plus />
        Добавить<span className="max-md:sr-only"> продажу</span>
      </Button>
    </Toolbar>
  );
}
