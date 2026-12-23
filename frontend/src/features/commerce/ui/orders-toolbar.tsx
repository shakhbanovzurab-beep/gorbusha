import { X } from "lucide-react";

import { SegmentedControl } from "@/components/segmented-control";
import { Toolbar, ToolbarSearch, ToolbarStrip } from "@/components/toolbar";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import { filterCount, ORDER_FILTERS, type OrderFilter } from "../model/order-filters";
import type { OrdersSummary } from "../model/orders";
import { integer } from "./orders-format";

/** Search, the order stage tabs and the store filter above the queue. */
export function OrdersToolbar({
  summary,
  filter,
  onFilterChange,
  query,
  onQueryChange,
  store,
  onStoreChange,
  found,
  more,
}: {
  summary: OrdersSummary | undefined;
  filter: OrderFilter;
  onFilterChange: (filter: OrderFilter) => void;
  query: string;
  onQueryChange: (query: string) => void;
  store: string | null;
  onStoreChange: (store: string | null) => void;
  /** Сколько строк показано и есть ли за ними ещё. */
  found: number;
  more: boolean;
}) {
  const count = (key: OrderFilter) => (summary ? filterCount(summary.counts, key) : undefined);
  const active = query.trim() !== "" || filter !== "all" || store !== null;

  return (
    <div className="flex flex-col gap-2">
      <Toolbar>
        <ToolbarSearch value={query} onChange={onQueryChange} label="Поиск по номеру, магазину или товару" />

        <ToolbarStrip>
          <SegmentedControl
            label="Стадия заказа"
            value={filter}
            onChange={onFilterChange}
            options={ORDER_FILTERS.map((option) => ({ ...option, count: count(option.key) }))}
          />

          <Select value={store ?? "all"} onValueChange={(value) => onStoreChange(value === "all" ? null : value)}>
            <SelectTrigger className="w-44" aria-label="Магазин">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="all">Все магазины</SelectItem>
                {summary?.counterparties.map((account) => (
                  <SelectItem key={account.id} value={account.id}>
                    {account.name}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>

          {active ? (
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                onQueryChange("");
                onFilterChange("all");
                onStoreChange(null);
              }}
            >
              <X />
              Сбросить
            </Button>
          ) : null}
        </ToolbarStrip>
      </Toolbar>

      <p className="text-muted-foreground text-xs">
        {more ? `Показаны первые ${integer(found)}` : `Найдено ${integer(found)}`}
        {summary ? ` из ${integer(filterCount(summary.counts, "all"))}` : null}
      </p>
    </div>
  );
}
