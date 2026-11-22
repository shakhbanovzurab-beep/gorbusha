import { Search, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import { STORE_STATUSES, type Store } from "../domain/store";
import type { StoreFilters } from "../model/filters";
import { storeTotals } from "../model/filters";

const STATUS_OPTIONS = [{ key: "all" as const, label: "Все" }, ...STORE_STATUSES];

/** Search, status, city and reset above the shops table. */
export function StoresToolbar({
  filters,
  onChange,
  stores,
  found,
  cities,
}: {
  filters: StoreFilters;
  onChange: (filters: StoreFilters) => void;
  stores: Store[];
  found: number;
  cities: string[];
}) {
  const totals = storeTotals(stores);
  const count = (key: "all" | "active" | "pending" | "paused") =>
    key === "all"
      ? totals.total
      : key === "active"
        ? totals.active
        : key === "pending"
          ? totals.pending
          : totals.paused;
  const active = filters.query.trim() !== "" || filters.status !== "all" || filters.city !== null;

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
            placeholder="Поиск по магазину, городу или контакту"
            aria-label="Поиск по магазину, городу или контакту"
            className="ps-8"
          />
        </div>

        <div className="flex h-8 max-w-full items-center gap-0.5 overflow-x-auto rounded-lg border border-border bg-muted/50 p-0.5 dark:border-input">
          {STATUS_OPTIONS.map((option) => (
            <button
              key={option.key}
              type="button"
              onClick={() => onChange({ ...filters, status: option.key })}
              className={
                filters.status === option.key
                  ? "flex h-full shrink-0 items-center gap-1.5 rounded-md bg-background px-3 font-medium text-sm shadow-xs"
                  : "flex h-full shrink-0 items-center gap-1.5 rounded-md px-3 text-muted-foreground text-sm hover:text-foreground"
              }
            >
              {option.label}
              <span className="text-xs tabular-nums opacity-60">{count(option.key)}</span>
            </button>
          ))}
        </div>

        <Select
          value={filters.city ?? "all"}
          onValueChange={(value) => onChange({ ...filters, city: value === "all" ? null : value })}
        >
          <SelectTrigger className="w-44" aria-label="Город">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="all">Все города</SelectItem>
              {cities.map((city) => (
                <SelectItem key={city} value={city}>
                  {city}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>

        {active ? (
          <Button type="button" variant="ghost" onClick={() => onChange({ query: "", status: "all", city: null })}>
            <X />
            Сбросить
          </Button>
        ) : null}
      </div>

      <p className="text-muted-foreground text-xs">
        Найдено {found} из {stores.length}
      </p>
    </div>
  );
}
