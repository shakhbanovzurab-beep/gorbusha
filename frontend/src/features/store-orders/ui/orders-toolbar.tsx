import { Plus, X } from "lucide-react";

import { SegmentedControl } from "@/components/segmented-control";
import { Toolbar, ToolbarSearch, ToolbarStrip } from "@/components/toolbar";
import { Button } from "@/components/ui/button";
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
      <Toolbar>
        <ToolbarSearch value={query} onChange={onQueryChange} label="Поиск по номеру, поставщику или товару" />

        <ToolbarStrip>
          <SegmentedControl
            label="Стадия закупки"
            value={filter}
            onChange={onFilterChange}
            options={STORE_ORDER_FILTERS.map((option) => ({ ...option, count: count(option.key) }))}
          />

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
        </ToolbarStrip>

        <Button asChild>
          <Link href="/store/products">
            <Plus />
            Собрать заказ
          </Link>
        </Button>
      </Toolbar>

      <p className="text-muted-foreground text-xs">
        Найдено {integer(found)} из {orders.length}
      </p>
    </div>
  );
}
