import { Plus, Search, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { integer } from "@/features/store-portal/domain/format";

import { DEFAULT_SALE_FILTERS, SALE_PERIODS, type SaleFilters, type SalePeriod } from "../domain/sale";

/** Поиск по продажам, ручная запись и период над таблицей. */
export function SalesToolbar({
  filters,
  onChange,
  onAdd,
  found,
}: {
  filters: SaleFilters;
  onChange: (filters: SaleFilters) => void;
  onAdd: () => void;
  found: number;
}) {
  const changed = filters.query !== "" || filters.period !== 30;

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-56 flex-1">
          <Search
            className="pointer-events-none absolute start-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            type="search"
            value={filters.query}
            onChange={(event) => onChange({ ...filters, query: event.target.value })}
            placeholder="Номер, покупатель или товар"
            aria-label="Поиск по продажам"
            className="ps-8"
          />
        </div>

        <Button type="button" onClick={onAdd}>
          <Plus />
          Добавить продажу
        </Button>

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

        {changed ? (
          <Button type="button" variant="ghost" onClick={() => onChange(DEFAULT_SALE_FILTERS)}>
            <X />
            Сбросить
          </Button>
        ) : null}
      </div>

      <p className="text-muted-foreground text-xs">Найдено {integer(found)}</p>
    </div>
  );
}
