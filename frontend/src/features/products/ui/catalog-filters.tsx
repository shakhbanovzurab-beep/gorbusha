import type { ChangeEvent } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { CatalogFilters, StockFilter } from "@/features/prices/domain/catalog-view";
import type { ProductCategory } from "@/features/prices/domain/categories";
import { usePricesStore } from "@/features/prices/model/prices-store";

import { CATEGORY_LABELS } from "../model/category-labels";

interface CatalogFiltersPanelProps {
  filters: CatalogFilters;
  onChange: (filters: CatalogFilters) => void;
  onReset: () => void;
}

const CATEGORIES = Object.keys(CATEGORY_LABELS) as ProductCategory[];
const STOCK_OPTIONS: { key: StockFilter; label: string }[] = [
  { key: "all", label: "Все" },
  { key: "in", label: "В наличии" },
  { key: "out", label: "Без остатка" },
];

const toggle = <T,>(list: T[], value: T): T[] =>
  list.includes(value) ? list.filter((item) => item !== value) : [...list, value];

/** The filter panel behind the toolbar button: price list, category, stock, price and offers. */
export function CatalogFiltersPanel({ filters, onChange, onReset }: CatalogFiltersPanelProps) {
  const priceLists = usePricesStore((state) => state.priceLists);
  const numberValue = (event: ChangeEvent<HTMLInputElement>) => {
    const parsed = Number(event.target.value);
    return event.target.value === "" || Number.isNaN(parsed) ? null : parsed;
  };
  const selectedCategories = new Set(filters.categories);

  return (
    <div className="flex max-h-[min(70vh,calc(var(--radix-popover-content-available-height)-var(--safe-top)))] w-[min(20rem,calc(100vw-2rem))] flex-col gap-4 overflow-y-auto overscroll-contain p-4">
      <div className="flex flex-col gap-1.5">
        <Label className="text-xs">Прайс</Label>
        <Select
          value={filters.priceListId ?? "all"}
          onValueChange={(value) => onChange({ ...filters, priceListId: value === "all" ? null : value })}
        >
          <SelectTrigger className="w-full" size="sm">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="all">Все прайсы</SelectItem>
              {priceLists.map((list) => (
                <SelectItem key={list.id} value={list.id}>
                  {list.file_name}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </div>

      <div className="flex flex-col gap-2">
        <Label className="text-xs">Категория</Label>
        <div className="grid grid-cols-2 gap-1">
          {CATEGORIES.map((category) => (
            <span key={category} className="flex items-center gap-2 text-sm">
              <Checkbox
                checked={selectedCategories.has(category)}
                onCheckedChange={() => onChange({ ...filters, categories: toggle(filters.categories, category) })}
                aria-label={CATEGORY_LABELS[category]}
              />
              {CATEGORY_LABELS[category]}
            </span>
          ))}
        </div>
      </div>

      <div className="flex flex-col gap-1.5">
        <Label className="text-xs">Остаток</Label>
        <div className="grid grid-cols-3 gap-1 rounded-lg bg-muted p-1">
          {STOCK_OPTIONS.map((option) => (
            <button
              key={option.key}
              type="button"
              onClick={() => onChange({ ...filters, stock: option.key })}
              className={
                filters.stock === option.key
                  ? "rounded-md bg-background px-1 py-1 font-medium text-xs shadow-xs pointer-coarse:py-2"
                  : "rounded-md px-1 py-1 text-muted-foreground text-xs pointer-coarse:py-2 hover:text-foreground"
              }
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>

      <div className="flex flex-col gap-1.5">
        <Label className="text-xs">Цена, ₽</Label>
        <div className="flex items-center gap-2">
          <Input
            type="number"
            inputMode="numeric"
            placeholder="от"
            value={filters.minPrice ?? ""}
            onChange={(event) => onChange({ ...filters, minPrice: numberValue(event) })}
          />
          <span className="text-muted-foreground">—</span>
          <Input
            type="number"
            inputMode="numeric"
            placeholder="до"
            value={filters.maxPrice ?? ""}
            onChange={(event) => onChange({ ...filters, maxPrice: numberValue(event) })}
          />
        </div>
      </div>

      <div className="flex flex-col gap-1.5">
        <Label className="text-xs">Предложений не меньше</Label>
        <Select
          value={String(filters.minOffers)}
          onValueChange={(value) => onChange({ ...filters, minOffers: Number(value) })}
        >
          <SelectTrigger className="w-full" size="sm">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {[1, 2, 3, 4].map((count) => (
                <SelectItem key={count} value={String(count)}>
                  {count === 1 ? "Любое" : `${count}+`}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </div>

      <Button type="button" variant="outline" size="sm" onClick={onReset}>
        Сбросить фильтры
      </Button>
    </div>
  );
}
