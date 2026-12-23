import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { countryName } from "@/features/prices/domain/places";
import { countryFlag } from "@/features/products/model/format";

import type { SupplierOption } from "../domain/supplier";
import { EMPTY_STORE_PRODUCT_FILTERS, type StockFilter, type StoreProductFilters } from "../model/products";

const STOCK_OPTIONS: { key: StockFilter; label: string }[] = [
  { key: "all", label: "Все" },
  { key: "in", label: "В наличии" },
  { key: "out", label: "Нет в наличии" },
];

const COUNTS = [1, 2, 3, 4, 5];

export function ProductsFilters({
  filters,
  onChange,
  suppliers,
  brands,
  countries,
}: {
  filters: StoreProductFilters;
  onChange: (filters: StoreProductFilters) => void;
  suppliers: SupplierOption[];
  brands: string[];
  countries: string[];
}) {
  const numberValue = (value: string) => {
    if (value === "") return null;
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  };
  const supplier = filters.suppliers.length === 1 ? filters.suppliers[0] : "all";
  const brand = filters.brands.length === 1 ? filters.brands[0] : "all";
  const country = filters.countries.length === 1 ? filters.countries[0] : "all";

  return (
    <div className="flex max-h-[min(70vh,calc(var(--radix-popover-content-available-height)-var(--safe-top)))] w-[min(20rem,calc(100vw-2rem))] flex-col gap-4 overflow-y-auto overscroll-contain p-4">
      <div className="flex flex-col gap-1.5">
        <Label className="text-xs">Поставщик</Label>
        <Select
          value={supplier}
          onValueChange={(value) => onChange({ ...filters, suppliers: value === "all" ? [] : [value] })}
        >
          <SelectTrigger className="w-full" size="sm" aria-label="Поставщик">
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
      </div>

      <div className="grid grid-cols-2 gap-2">
        <div className="flex flex-col gap-1.5">
          <Label className="text-xs">Бренд</Label>
          <Select
            value={brand}
            onValueChange={(value) => onChange({ ...filters, brands: value === "all" ? [] : [value] })}
          >
            <SelectTrigger className="w-full" size="sm" aria-label="Бренд">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="all">Все бренды</SelectItem>
                {brands.map((item) => (
                  <SelectItem key={item} value={item}>
                    {item}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>
        <div className="flex flex-col gap-1.5">
          <Label className="text-xs">Страна</Label>
          <Select
            value={country}
            onValueChange={(value) => onChange({ ...filters, countries: value === "all" ? [] : [value] })}
          >
            <SelectTrigger className="w-full" size="sm" aria-label="Страна">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="all">Все страны</SelectItem>
                {countries.map((code) => (
                  <SelectItem key={code} value={code}>
                    {countryFlag(code)} {countryName(code)}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>
      </div>

      <div className="flex flex-col gap-1.5">
        <Label className="text-xs">Цена поставщика, ₽</Label>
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
                  ? "rounded-md bg-background px-1 py-1 font-medium text-xs shadow-xs pointer-coarse:py-2"
                  : "rounded-md px-1 py-1 text-muted-foreground text-xs pointer-coarse:py-2 hover:text-foreground"
              }
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <div className="flex flex-col gap-1.5">
          <Label className="text-xs">Предложений от</Label>
          <Select
            value={String(filters.minOffers)}
            onValueChange={(value) => onChange({ ...filters, minOffers: Number(value) })}
          >
            <SelectTrigger className="w-full" size="sm" aria-label="Минимум предложений">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                {COUNTS.map((count) => (
                  <SelectItem key={count} value={String(count)}>
                    {count === 1 ? "Любое" : `${count}+`}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>
        <div className="flex flex-col gap-1.5">
          <Label className="text-xs">Поставщиков от</Label>
          <Select
            value={String(filters.minSuppliers)}
            onValueChange={(value) => onChange({ ...filters, minSuppliers: Number(value) })}
          >
            <SelectTrigger className="w-full" size="sm" aria-label="Минимум поставщиков">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                {COUNTS.map((count) => (
                  <SelectItem key={count} value={String(count)}>
                    {count === 1 ? "Любое" : `${count}+`}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>
      </div>

      <Button type="button" variant="outline" size="sm" onClick={() => onChange(EMPTY_STORE_PRODUCT_FILTERS)}>
        Сбросить фильтры
      </Button>
    </div>
  );
}
