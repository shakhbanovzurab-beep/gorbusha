import { Plus, Search, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { integer } from "@/features/store-portal/domain/format";
import { Link } from "@/lib/navigation";

import { STORE_ORDER_FILTERS, type StoreOrder, type StoreOrderFilter, storeOrderStats } from "../domain/order";

/** Search, status tabs and the supplier filter above the purchase orders. */
export function OrdersToolbar({
  orders,
  filter,
  onFilterChange,
  query,
  onQueryChange,
  supplier,
  onSupplierChange,
  suppliers,
  found,
}: {
  orders: StoreOrder[];
  filter: StoreOrderFilter;
  onFilterChange: (filter: StoreOrderFilter) => void;
  query: string;
  onQueryChange: (query: string) => void;
  supplier: string | null;
  onSupplierChange: (supplier: string | null) => void;
  suppliers: string[];
  found: number;
}) {
  const stats = storeOrderStats(orders);
  const count = (key: StoreOrderFilter) => (key === "all" ? orders.length : stats[key]);
  const active = query.trim() !== "" || filter !== "all" || supplier !== null;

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
            placeholder="Поиск по номеру, поставщику или товару"
            aria-label="Поиск по номеру, поставщику или товару"
            className="ps-8"
          />
        </div>

        <div className="flex h-8 max-w-full items-center gap-0.5 overflow-x-auto rounded-lg border border-border bg-muted/50 p-0.5 dark:border-input">
          {STORE_ORDER_FILTERS.map((option) => (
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

        <Select value={supplier ?? "all"} onValueChange={(value) => onSupplierChange(value === "all" ? null : value)}>
          <SelectTrigger className="w-44" aria-label="Поставщик">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="all">Все поставщики</SelectItem>
              {suppliers.map((name) => (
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
              onSupplierChange(null);
            }}
          >
            <X />
            Сбросить
          </Button>
        ) : null}

        <Button asChild>
          <Link href="/store/products">
            <Plus />
            Собрать заказ
          </Link>
        </Button>
      </div>

      <p className="text-muted-foreground text-xs">
        Найдено {integer(found)} из {orders.length}
      </p>
    </div>
  );
}
