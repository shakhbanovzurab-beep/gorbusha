"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { RefreshCw, Search } from "lucide-react";
import { toast } from "sonner";

import { SortSelect } from "@/components/sort-select";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { ProductCategory } from "@/features/prices/domain/categories";
import { CATEGORY_LABELS } from "@/features/products/ui/format";
import { useRefreshOnFocus } from "@/hooks/use-refresh-on-focus";
import { useSearchParams } from "@/lib/navigation";

import type { SupplierProfile } from "../domain/supplier";
import { listMarket, listMarketSuppliers } from "../model/market-api";
import type { StoreProductRow } from "../model/products";
import { SupplierDirectoryBody } from "./supplier-directory-body";
import { SupplierSheet } from "./supplier-sheet";
import { SuppliersStats } from "./suppliers-stats";

type SupplierSort = "rating" | "products" | "delivery" | "name";

const SORT_LABELS: Record<SupplierSort, string> = {
  rating: "По рейтингу",
  products: "По числу товаров",
  delivery: "По скорости доставки",
  name: "По названию",
};

/** Справочник поставщиков и рыночные строки одной пачкой. */
async function loadDirectory(): Promise<{ directory: SupplierProfile[]; market: StoreProductRow[] }> {
  const [directory, market] = await Promise.all([listMarketSuppliers(), listMarket()]);
  return { directory, market };
}

/** The real supplier directory of the platform, loaded from the market and kept in sync on focus. */
export function SuppliersScreen() {
  const params = useSearchParams();
  const [query, setQuery] = useState(() => params.get("q") ?? "");
  const [city, setCity] = useState("all");
  const [sort, setSort] = useState<SupplierSort>("rating");
  const [suppliers, setSuppliers] = useState<SupplierProfile[]>([]);
  const [rows, setRows] = useState<StoreProductRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<SupplierProfile | null>(null);

  const load = useCallback((showSpinner: boolean) => {
    if (showSpinner) setLoading(true);
    return loadDirectory()
      .then(({ directory, market }) => {
        setSuppliers(directory);
        setRows(market);
        setSelected((current) => (current ? (directory.find((item) => item.id === current.id) ?? null) : null));
      })
      .catch(() => toast.error("Не удалось загрузить поставщиков"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    // Начальная загрузка: состояние приходит из сети, а не вычисляется из props.
    // react-doctor-disable-next-line react-hooks-js/set-state-in-effect
    void load(false);
  }, [load]);

  // Возвращение на вкладку подтягивает свежие прайсы и новых поставщиков.
  useRefreshOnFocus(() => void load(true));

  const cities = useMemo(
    () =>
      [...new Set(suppliers.map((supplier) => supplier.city).filter(Boolean))].sort((left, right) =>
        left.localeCompare(right, "ru"),
      ),
    [suppliers],
  );

  const visible = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase();
    return suppliers
      .filter((supplier) => {
        if (city !== "all" && supplier.city !== city) return false;
        if (!needle) return true;
        return [
          supplier.name,
          supplier.city,
          ...supplier.categories.map((category) => CATEGORY_LABELS[category as ProductCategory]),
        ]
          .join(" ")
          .toLocaleLowerCase()
          .includes(needle);
      })
      .toSorted((left, right) => {
        if (sort === "name") return left.name.localeCompare(right.name, "ru");
        if (sort === "delivery") return (left.deliveryDays ?? 999) - (right.deliveryDays ?? 999);
        if (sort === "products") return right.products - left.products;
        return (right.rating ?? 0) - (left.rating ?? 0);
      });
  }, [query, city, sort, suppliers]);

  const reset = () => {
    setQuery("");
    setCity("all");
  };

  const sheetProducts = selected
    ? [
        ...new Map(
          rows
            .filter((row) => row.best.supplierId === selected.id)
            .map((row) => [
              row.product.key,
              {
                key: row.product.key,
                name: row.product.name,
                category: row.product.category,
                price: row.price,
                stock: row.stock,
                sku: row.best.sku,
              },
            ]),
        ).values(),
      ]
    : [];

  return (
    <div className="mx-auto flex w-full max-w-[96rem] flex-col gap-6 pb-16">
      <h1 className="sr-only">Поставщики</h1>

      <SuppliersStats suppliers={suppliers} />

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
            placeholder="Поиск по названию, городу или категории"
            aria-label="Поиск по названию, городу или категории"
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
              {cities.map((item) => (
                <SelectItem key={item} value={item}>
                  {item}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
        <SortSelect value={sort} onChange={setSort} options={SORT_LABELS} className="w-52" />
        <Button type="button" variant="outline" onClick={() => void load(true)} disabled={loading}>
          <RefreshCw className={loading ? "animate-spin" : undefined} />
          Обновить
        </Button>
        {query || city !== "all" ? (
          <Button type="button" variant="ghost" onClick={reset}>
            Сбросить
          </Button>
        ) : null}
      </div>

      <SupplierDirectoryBody
        loading={loading}
        suppliers={suppliers}
        visible={visible}
        onOpen={setSelected}
        onReset={reset}
      />

      <SupplierSheet supplier={selected} products={sheetProducts} onClose={() => setSelected(null)} />
    </div>
  );
}
