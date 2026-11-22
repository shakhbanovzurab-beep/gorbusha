import { Search, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import type { Order } from "../domain/orders";
import { ORDER_FILTERS, type OrderFilter, orderStats } from "../model/order-filters";

/** Search, the order stage tabs and the store filter above the queue. */
export function OrdersToolbar({
  orders,
  filter,
  onFilterChange,
  query,
  onQueryChange,
  store,
  onStoreChange,
  stores,
  found,
}: {
  orders: Order[];
  filter: OrderFilter;
  onFilterChange: (filter: OrderFilter) => void;
  query: string;
  onQueryChange: (query: string) => void;
  store: string | null;
  onStoreChange: (store: string | null) => void;
  stores: string[];
  found: number;
}) {
  const stats = orderStats(orders);
  const count = (key: OrderFilter) => (key === "all" ? orders.length : key === "done" ? stats.done : stats[key]);
  const active = query.trim() !== "" || filter !== "all" || store !== null;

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
            value={query}
            onChange={(event) => onQueryChange(event.target.value)}
            placeholder="Поиск по номеру, магазину или товару"
            aria-label="Поиск по номеру, магазину или товару"
            className="ps-8"
          />
        </div>

        <div className="flex h-8 max-w-full items-center gap-0.5 overflow-x-auto rounded-lg border border-border bg-muted/50 p-0.5 dark:border-input">
          {ORDER_FILTERS.map((option) => (
            <button
              key={option.key}
              type="button"
              onClick={() => onFilterChange(option.key)}
              className={
                filter === option.key
                  ? "flex h-full shrink-0 items-center gap-1.5 rounded-md bg-background px-3 font-medium text-sm shadow-xs"
                  : "flex h-full shrink-0 items-center gap-1.5 rounded-md px-3 text-muted-foreground text-sm hover:text-foreground"
              }
            >
              {option.label}
              <span className="text-xs tabular-nums opacity-60">{count(option.key)}</span>
            </button>
          ))}
        </div>

        <Select value={store ?? "all"} onValueChange={(value) => onStoreChange(value === "all" ? null : value)}>
          <SelectTrigger className="w-44" aria-label="Магазин">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="all">Все магазины</SelectItem>
              {stores.map((name) => (
                <SelectItem key={name} value={name}>
                  {name}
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
      </div>

      <p className="text-muted-foreground text-xs">
        Найдено {found} из {orders.length}
      </p>
    </div>
  );
}
