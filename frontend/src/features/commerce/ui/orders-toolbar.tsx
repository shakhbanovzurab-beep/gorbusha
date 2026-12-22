import { X } from "lucide-react";

import { SegmentedControl } from "@/components/segmented-control";
import { Toolbar, ToolbarSearch, ToolbarStrip } from "@/components/toolbar";
import { Button } from "@/components/ui/button";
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
        </ToolbarStrip>
      </Toolbar>

      <p className="text-muted-foreground text-xs">
        Найдено {found} из {orders.length}
      </p>
    </div>
  );
}
