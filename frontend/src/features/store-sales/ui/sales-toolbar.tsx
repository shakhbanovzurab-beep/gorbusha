import { Search, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { integer } from "@/features/store-portal/domain/format";

import {
  EMPTY_SALE_FILTERS,
  SALE_CHANNELS,
  type SaleChannelFilter,
  type SaleFilters,
  type SalePeriod,
  type StoreSale,
} from "../domain/sale";

const PERIODS: { value: string; label: string }[] = [
  { value: "7", label: "7 дней" },
  { value: "30", label: "30 дней" },
  { value: "0", label: "Всё время" },
];

/** Поиск, каналы продаж и период над таблицей. */
export function SalesToolbar({
  sales,
  filters,
  onChange,
  found,
}: {
  sales: StoreSale[];
  filters: SaleFilters;
  onChange: (filters: SaleFilters) => void;
  found: number;
}) {
  const count = (channel: SaleChannelFilter) =>
    channel === "all" ? sales.length : sales.filter((sale) => sale.channel === channel).length;
  const changed = filters.query !== "" || filters.channel !== "all" || filters.period !== 30;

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

        <Select
          value={String(filters.period)}
          onValueChange={(value) => onChange({ ...filters, period: Number(value) as SalePeriod })}
        >
          <SelectTrigger className="w-36" aria-label="Период">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {PERIODS.map((period) => (
              <SelectItem key={period.value} value={period.value}>
                {period.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        {changed ? (
          <Button type="button" variant="ghost" onClick={() => onChange(EMPTY_SALE_FILTERS)}>
            <X />
            Сбросить
          </Button>
        ) : null}
      </div>

      <div className="flex h-8 items-center gap-0.5 overflow-x-auto rounded-lg border bg-muted/50 p-0.5">
        {[{ key: "all" as const, label: "Все каналы" }, ...SALE_CHANNELS].map((option) => (
          <button
            key={option.key}
            type="button"
            onClick={() => onChange({ ...filters, channel: option.key as SaleChannelFilter })}
            className={
              filters.channel === option.key
                ? "flex h-full shrink-0 items-center gap-1.5 rounded-md bg-background px-3 font-medium text-sm shadow-xs"
                : "flex h-full shrink-0 items-center gap-1.5 rounded-md px-3 text-muted-foreground text-sm hover:text-foreground"
            }
          >
            {option.label}
            <span className="text-xs tabular-nums opacity-60">{count(option.key as SaleChannelFilter)}</span>
          </button>
        ))}
      </div>

      <p className="text-muted-foreground text-xs">
        Найдено {integer(found)} из {integer(sales.length)}
      </p>
    </div>
  );
}
