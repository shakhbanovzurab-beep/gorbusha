"use client";

import { useMemo, useState } from "react";

import { Factory, Search } from "lucide-react";

import { SortSelect } from "@/components/sort-select";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { buildCatalog } from "@/features/prices/domain/catalog";
import { usePricesStore } from "@/features/prices/model/prices-store";
import { useSearchParams } from "@/lib/navigation";

import { SUPPLIER_CITIES, SUPPLIER_DIRECTORY } from "../data/suppliers";
import type { SupplierProfile } from "../domain/supplier";
import { supplierProducts, supplierStatsMap } from "../model/supplier-stats";
import { SupplierCard } from "./supplier-card";
import { SupplierSheet } from "./supplier-sheet";
import { SuppliersStats } from "./suppliers-stats";

type SupplierSort = "rating" | "products" | "delivery" | "name";

const SORT_LABELS: Record<SupplierSort, string> = {
  rating: "По рейтингу",
  products: "По числу товаров",
  delivery: "По скорости доставки",
  name: "По названию",
};

/** The supplier directory: every partner of the platform with their range, terms and contacts. */
export function SuppliersScreen() {
  const lists = usePricesStore((state) => state.priceLists);
  const products = usePricesStore((state) => state.products);
  const suppliers = usePricesStore((state) => state.suppliers);
  const catalog = useMemo(() => buildCatalog(lists, products, suppliers), [lists, products, suppliers]);
  const stats = useMemo(
    () =>
      supplierStatsMap(
        catalog,
        lists,
        SUPPLIER_DIRECTORY.map((supplier) => supplier.id),
      ),
    [catalog, lists],
  );

  const params = useSearchParams();
  const [query, setQuery] = useState(() => params.get("q") ?? "");
  const [city, setCity] = useState("all");
  const [sort, setSort] = useState<SupplierSort>("rating");
  const [selected, setSelected] = useState<SupplierProfile | null>(null);

  const visible = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase();
    return SUPPLIER_DIRECTORY.filter((supplier) => {
      if (city !== "all" && supplier.city !== city) return false;
      if (!needle) return true;
      return [supplier.name, supplier.legalName, supplier.specialization, supplier.city, ...supplier.tags]
        .join(" ")
        .toLocaleLowerCase()
        .includes(needle);
    }).toSorted((left, right) => {
      if (sort === "name") return left.name.localeCompare(right.name, "ru");
      if (sort === "delivery") return left.deliveryDays - right.deliveryDays;
      if (sort === "products") return (stats[right.id]?.products ?? 0) - (stats[left.id]?.products ?? 0);
      return right.rating - left.rating;
    });
  }, [query, city, sort, stats]);

  const reset = () => {
    setQuery("");
    setCity("all");
  };

  const sheetProducts = selected
    ? supplierProducts(catalog, selected.id).map((product) => {
        const offer = product.offers.find((item) => item.supplierId === selected.id);
        return {
          key: product.key,
          name: product.name,
          category: product.category,
          price: offer?.price ?? product.best.price,
          stock: offer?.stock ?? null,
          sku: offer?.sku ?? null,
        };
      })
    : [];

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-16">
      <h1 className="sr-only">Поставщики</h1>

      <SuppliersStats suppliers={SUPPLIER_DIRECTORY} stats={stats} />

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-56 flex-1">
          <Search
            className="pointer-events-none absolute start-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Поиск по названию, городу или специализации"
            aria-label="Поиск по названию, городу или специализации"
            className="ps-8"
          />
        </div>
        <Select value={city} onValueChange={setCity}>
          <SelectTrigger className="w-44" aria-label="Город">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="all">Все города</SelectItem>
              {SUPPLIER_CITIES.map((item) => (
                <SelectItem key={item} value={item}>
                  {item}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
        <SortSelect value={sort} onChange={setSort} options={SORT_LABELS} className="w-52" />
        {query || city !== "all" ? (
          <Button type="button" variant="ghost" onClick={reset}>
            Сбросить
          </Button>
        ) : null}
      </div>

      {visible.length === 0 ? (
        <div className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
          <Factory className="size-8 text-muted-foreground" aria-hidden="true" />
          <div>
            <p className="font-medium">Поставщики не найдены</p>
            <p className="text-muted-foreground text-sm">Измените запрос или сбросьте фильтры.</p>
          </div>
          <Button type="button" variant="outline" onClick={reset}>
            Сбросить фильтры
          </Button>
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {visible.map((supplier) => (
            <SupplierCard key={supplier.id} supplier={supplier} stats={stats[supplier.id]} onOpen={setSelected} />
          ))}
        </div>
      )}

      <SupplierSheet
        supplier={selected}
        stats={selected ? stats[selected.id] : undefined}
        products={sheetProducts}
        onClose={() => setSelected(null)}
      />
    </div>
  );
}
