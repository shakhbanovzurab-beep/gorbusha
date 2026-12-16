import { FolderCog, Plus, Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { StoreMarkupControl } from "@/features/store-catalog/ui/markup-control";
import { integer } from "@/features/store-portal/domain/format";

import { categoryOptions } from "../domain/category-tree";
import { STOCK_FILTERS, type StockFilter } from "../domain/product";
import type { ProductCategory } from "../model/categories";

/** Поиск, состояние остатка и добавление товара над «Моими товарами». */
export function ProductsToolbar({
  query,
  onQueryChange,
  stock,
  onStockChange,
  category,
  categories,
  onCategoryChange,
  onManageCategories,
  total,
  onAdd,
}: {
  query: string;
  onQueryChange: (query: string) => void;
  stock: StockFilter;
  onStockChange: (stock: StockFilter) => void;
  category: string;
  categories: ProductCategory[];
  onCategoryChange: (category: string) => void;
  onManageCategories: () => void;
  total: number;
  onAdd: () => void;
}) {
  const options = categoryOptions(categories);
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-x-1.5 gap-y-2">
        <div className="relative min-w-0 grow basis-full md:basis-56 xl:basis-0">
          <Search
            className="pointer-events-none absolute start-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            type="search"
            value={query}
            onChange={(event) => onQueryChange(event.target.value)}
            placeholder={`Всего ${integer(total)}: название, артикул или поставщик`}
            aria-label="Поиск по названию, артикулу или поставщику"
            className="ps-8"
          />
        </div>

        <Select value={category || "all"} onValueChange={(value) => onCategoryChange(value === "all" ? "" : value)}>
          <SelectTrigger className="w-36 shrink-0" aria-label="Категория">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Все категории</SelectItem>
            {options.map((item) => (
              <SelectItem key={item.name} value={item.name}>
                {item.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        <Button type="button" variant="outline" size="sm" onClick={onManageCategories}>
          <FolderCog />
          Категории
        </Button>

        <div className="flex h-8 max-w-full shrink-0 items-center gap-0.5 overflow-x-auto rounded-lg border border-border bg-muted/50 p-0.5 dark:border-input">
          {STOCK_FILTERS.map((option) => (
            <button
              key={option.key}
              type="button"
              onClick={() => onStockChange(option.key)}
              className={
                stock === option.key
                  ? "flex h-full shrink-0 items-center gap-1.5 rounded-md bg-background px-2.5 font-medium text-sm shadow-xs"
                  : "flex h-full shrink-0 items-center gap-1.5 rounded-md px-2.5 text-muted-foreground text-sm hover:text-foreground"
              }
            >
              {option.label}
            </button>
          ))}
        </div>

        <StoreMarkupControl />

        <Button type="button" size="sm" onClick={onAdd}>
          <Plus />
          Добавить товар
        </Button>
      </div>
    </div>
  );
}
