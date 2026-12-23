import { Plus, X } from "lucide-react";

import { SegmentedControl } from "@/components/segmented-control";
import { Toolbar, ToolbarSearch, ToolbarStrip } from "@/components/toolbar";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { integer } from "@/features/store-portal/domain/format";
import { Link } from "@/lib/navigation";

import { filterCount, STORE_ORDER_FILTERS, type StoreOrderFilter } from "../domain/order";
import type { OrdersSummary } from "../model/orders";

/** Search, status tabs and the supplier filter above the purchase orders. */
export function OrdersToolbar({
  summary,
  drafts,
  filter,
  onFilterChange,
  query,
  onQueryChange,
  supplier,
  onSupplierChange,
  found,
  more,
}: {
  summary: OrdersSummary | undefined;
  /** Сколько черновиков собрано. */
  drafts: number;
  filter: StoreOrderFilter;
  onFilterChange: (filter: StoreOrderFilter) => void;
  query: string;
  onQueryChange: (query: string) => void;
  supplier: string | null;
  onSupplierChange: (supplier: string | null) => void;
  /** Сколько строк показано и есть ли за ними ещё. */
  found: number;
  more: boolean;
}) {
  const count = (key: StoreOrderFilter) => (summary ? filterCount(summary.counts, drafts, key) : undefined);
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
        {more ? `Показаны первые ${integer(found)}` : `Найдено ${integer(found)}`}
        {summary ? ` из ${integer(filterCount(summary.counts, drafts, "all"))}` : null}
      </p>
    </div>
  );
}
