import { Plus, Search, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { integer } from "@/features/store-portal/domain/format";

import { STOCK_FILTERS, type StockFilter } from "../domain/product";

/** Поиск, состояние остатка и добавление товара над «Моими товарами». */
export function ProductsToolbar({
  query,
  onQueryChange,
  stock,
  onStockChange,
  found,
  onAdd,
}: {
  query: string;
  onQueryChange: (query: string) => void;
  stock: StockFilter;
  onStockChange: (stock: StockFilter) => void;
  found: number;
  onAdd: () => void;
}) {
  const active = query.trim() !== "" || stock !== "all";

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
            placeholder="Название, артикул или поставщик"
            aria-label="Поиск по названию, артикулу или поставщику"
            className="ps-8"
          />
        </div>

        <div className="flex h-8 max-w-full items-center gap-0.5 overflow-x-auto rounded-lg border border-border bg-muted/50 p-0.5 dark:border-input">
          {STOCK_FILTERS.map((option) => (
            <button
              key={option.key}
              type="button"
              onClick={() => onStockChange(option.key)}
              className={
                stock === option.key
                  ? "flex h-full shrink-0 items-center gap-1.5 rounded-md bg-background px-3 font-medium text-sm shadow-xs"
                  : "flex h-full shrink-0 items-center gap-1.5 rounded-md px-3 text-muted-foreground text-sm hover:text-foreground"
              }
            >
              {option.label}
            </button>
          ))}
        </div>

        {active ? (
          <Button
            type="button"
            variant="ghost"
            onClick={() => {
              onQueryChange("");
              onStockChange("all");
            }}
          >
            <X />
            Сбросить
          </Button>
        ) : null}

        <Button type="button" onClick={onAdd}>
          <Plus />
          Добавить товар
        </Button>
      </div>

      <p className="text-muted-foreground text-xs">Найдено {integer(found)}</p>
    </div>
  );
}
