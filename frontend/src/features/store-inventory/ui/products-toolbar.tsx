import type { ReactNode } from "react";

import { FolderCog, Plus } from "lucide-react";

import { SegmentedControl } from "@/components/segmented-control";
import { Toolbar, ToolbarSearch, ToolbarStrip } from "@/components/toolbar";
import { Button } from "@/components/ui/button";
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
  children,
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
  /** Дополнительные фильтры экрана. */
  children?: ReactNode;
}) {
  const options = categoryOptions(categories);
  return (
    <Toolbar>
      <ToolbarSearch
        value={query}
        onChange={onQueryChange}
        label={`Всего ${integer(total)}: название, артикул или поставщик`}
      />

      <ToolbarStrip>
        <Select value={category || "all"} onValueChange={(value) => onCategoryChange(value === "all" ? "" : value)}>
          <SelectTrigger className="w-36" aria-label="Категория">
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

        <SegmentedControl label="Наличие" value={stock} onChange={onStockChange} options={STOCK_FILTERS} />

        {children}

        <StoreMarkupControl />
      </ToolbarStrip>

      <Button type="button" size="sm" onClick={onAdd}>
        <Plus />
        Добавить<span className="max-md:sr-only"> товар</span>
      </Button>
    </Toolbar>
  );
}
