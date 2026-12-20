import { Combine, Download, ListFilter, Search, X } from "lucide-react";

import { SortSelect } from "@/components/sort-select";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { ProductCategory } from "@/features/prices/domain/categories";
import { CATEGORY_LABELS } from "@/features/products/ui/format";

import type { SupplierOption } from "../domain/supplier";
import {
  EMPTY_STORE_PRODUCT_FILTERS,
  STORE_SORT_LABELS,
  type StoreProductFilters,
  type StoreProductSort,
} from "../model/products";
import { StoreMarkupControl } from "./markup-control";
import { ProductsFilters } from "./products-filters";

const CATEGORIES = Object.keys(CATEGORY_LABELS) as ProductCategory[];

export function ProductsToolbar({
  filters,
  onChange,
  sort,
  onSortChange,
  suppliers,
  brands,
  countries,
  onOverlaps,
  onExport,
}: {
  filters: StoreProductFilters;
  onChange: (filters: StoreProductFilters) => void;
  sort: StoreProductSort;
  onSortChange: (sort: StoreProductSort) => void;
  suppliers: SupplierOption[];
  brands: string[];
  countries: string[];
  onOverlaps: () => void;
  onExport: () => void;
}) {
  const active =
    (filters.suppliers.length > 0 ? 1 : 0) +
    (filters.categories.length > 0 ? 1 : 0) +
    (filters.brands.length > 0 ? 1 : 0) +
    (filters.countries.length > 0 ? 1 : 0) +
    (filters.stock !== "all" ? 1 : 0) +
    (filters.minPrice !== null || filters.maxPrice !== null ? 1 : 0) +
    (filters.minOffers > 1 ? 1 : 0) +
    (filters.minSuppliers > 1 ? 1 : 0);
  const category = filters.categories.length === 1 ? filters.categories[0] : "all";

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-x-1.5 gap-y-2">
        <div className="relative min-w-0 grow basis-full md:basis-64 xl:basis-0">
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
          value={category}
          onValueChange={(value) =>
            onChange({ ...filters, categories: value === "all" ? [] : [value as ProductCategory] })
          }
        >
          <SelectTrigger className="w-36 shrink-0" aria-label="Категория">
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

        <SortSelect value={sort} onChange={onSortChange} options={STORE_SORT_LABELS} className="w-48 shrink-0" />

        <Popover>
          <PopoverTrigger asChild>
            <Button type="button" variant="outline" size="sm">
              <ListFilter />
              Фильтры
              {active > 0 ? <Badge variant="secondary">{active}</Badge> : null}
            </Button>
          </PopoverTrigger>
          <PopoverContent align="start" className="w-auto p-0">
            <ProductsFilters
              filters={filters}
              onChange={onChange}
              suppliers={suppliers}
              brands={brands}
              countries={countries}
            />
          </PopoverContent>
        </Popover>

        <Button type="button" variant="outline" size="sm" onClick={onOverlaps}>
          <Combine />
          Пересечения
        </Button>

        <StoreMarkupControl />

        <Button type="button" variant="outline" size="sm" onClick={onExport}>
          <Download />
          Экспорт
        </Button>

        {active > 0 || filters.query ? (
          <Button type="button" variant="ghost" size="sm" onClick={() => onChange(EMPTY_STORE_PRODUCT_FILTERS)}>
            <X />
            Сбросить
          </Button>
        ) : null}
      </div>
    </div>
  );
}
