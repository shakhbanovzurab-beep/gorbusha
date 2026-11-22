import { ListFilter, Search, X } from "lucide-react";

import { SortSelect } from "@/components/sort-select";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { ProductCategory } from "@/features/prices/domain/categories";
import { CATEGORY_LABELS } from "@/features/products/ui/format";
import { integer } from "@/features/store-portal/domain/format";

import type { SupplierProfile } from "../domain/supplier";
import {
  EMPTY_STORE_PRODUCT_FILTERS,
  STORE_SORT_LABELS,
  type StockFilter,
  type StoreProductFilters,
  type StoreProductSort,
} from "../model/products";

const CATEGORIES = Object.keys(CATEGORY_LABELS) as ProductCategory[];
const STOCK_OPTIONS: { key: StockFilter; label: string }[] = [
  { key: "all", label: "Все" },
  { key: "in", label: "В наличии" },
  { key: "out", label: "Нет в наличии" },
];

export function ProductsToolbar({
  filters,
  onChange,
  sort,
  onSortChange,
  suppliers,
  found,
}: {
  filters: StoreProductFilters;
  onChange: (filters: StoreProductFilters) => void;
  sort: StoreProductSort;
  onSortChange: (sort: StoreProductSort) => void;
  suppliers: SupplierProfile[];
  found: number;
}) {
  const active =
    (filters.suppliers.length > 0 ? 1 : 0) +
    (filters.categories.length > 0 ? 1 : 0) +
    (filters.stock !== "all" ? 1 : 0) +
    (filters.minPrice !== null || filters.maxPrice !== null ? 1 : 0);
  const supplier = filters.suppliers.length === 1 ? filters.suppliers[0] : "all";
  const category = filters.categories.length === 1 ? filters.categories[0] : "all";
  const numberValue = (value: string) => {
    if (value === "") return null;
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  };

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
            value={filters.query}
            onChange={(event) => onChange({ ...filters, query: event.target.value })}
            placeholder="Поиск по товару, бренду, артикулу или поставщику"
            aria-label="Поиск по товару, бренду, артикулу или поставщику"
            className="ps-8"
          />
        </div>

        <Select
          value={supplier}
          onValueChange={(value) => onChange({ ...filters, suppliers: value === "all" ? [] : [value] })}
        >
          <SelectTrigger className="w-48" aria-label="Поставщик">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="all">Все поставщики</SelectItem>
              {suppliers.map((item) => (
                <SelectItem key={item.id} value={item.id}>
                  {item.name}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>

        <Select
          value={category}
          onValueChange={(value) =>
            onChange({ ...filters, categories: value === "all" ? [] : [value as ProductCategory] })
          }
        >
          <SelectTrigger className="w-44" aria-label="Категория">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="all">Все категории</SelectItem>
              {CATEGORIES.map((item) => (
                <SelectItem key={item} value={item}>
                  {CATEGORY_LABELS[item]}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>

        <Popover>
          <PopoverTrigger asChild>
            <Button type="button" variant="outline" size="sm">
              <ListFilter />
              Фильтры
              {active > 0 ? <Badge variant="secondary">{active}</Badge> : null}
            </Button>
          </PopoverTrigger>
          <PopoverContent align="start" className="w-72 p-4">
            <div className="flex flex-col gap-4">
              <div className="flex flex-col gap-1.5">
                <Label className="text-xs">Цена, ₽</Label>
                <div className="flex items-center gap-2">
                  <Input
                    type="number"
                    inputMode="numeric"
                    placeholder="от"
                    value={filters.minPrice ?? ""}
                    onChange={(event) => onChange({ ...filters, minPrice: numberValue(event.target.value) })}
                  />
                  <span className="text-muted-foreground">—</span>
                  <Input
                    type="number"
                    inputMode="numeric"
                    placeholder="до"
                    value={filters.maxPrice ?? ""}
                    onChange={(event) => onChange({ ...filters, maxPrice: numberValue(event.target.value) })}
                  />
                </div>
              </div>
              <div className="flex flex-col gap-1.5">
                <Label className="text-xs">Наличие</Label>
                <div className="grid grid-cols-3 gap-1 rounded-lg bg-muted p-1">
                  {STOCK_OPTIONS.map((option) => (
                    <button
                      key={option.key}
                      type="button"
                      onClick={() => onChange({ ...filters, stock: option.key })}
                      className={
                        filters.stock === option.key
                          ? "rounded-md bg-background px-1 py-1 font-medium text-xs shadow-xs"
                          : "rounded-md px-1 py-1 text-muted-foreground text-xs hover:text-foreground"
                      }
                    >
                      {option.label}
                    </button>
                  ))}
                </div>
              </div>
              <Button type="button" variant="outline" size="sm" onClick={() => onChange(EMPTY_STORE_PRODUCT_FILTERS)}>
                Сбросить фильтры
              </Button>
            </div>
          </PopoverContent>
        </Popover>

        <SortSelect value={sort} onChange={onSortChange} options={STORE_SORT_LABELS} className="w-48" />
        {active > 0 || filters.query ? (
          <Button type="button" variant="ghost" onClick={() => onChange(EMPTY_STORE_PRODUCT_FILTERS)}>
            <X />
            Сбросить
          </Button>
        ) : null}
      </div>
      <p className="text-muted-foreground text-xs">Найдено {integer(found)} товаров</p>
    </div>
  );
}
