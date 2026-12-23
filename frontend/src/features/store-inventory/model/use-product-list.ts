import { useInfiniteQuery, useQuery } from "@tanstack/react-query";

import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { LIVE_FALLBACK_MS, useLiveData } from "@/hooks/use-live-data";

import type { StockFilter } from "../domain/product";
import type { OriginFilter } from "../domain/supply";
import { loadCategories } from "./categories";
import { loadProducts } from "./products";
import { useSupplyOverview } from "./use-supply";

const EMPTY_TOTALS = { count: 0, units: 0, supplyUnits: 0, purchaseValue: 0, retailValue: 0 };

type ProductListFilters = { query: string; stock: StockFilter; category: string; origin: OriginFilter };

/** Товары магазина по фильтрам, их категории и итоги; `supply` — только при включённой трансляции. */
export function useProductList({ query, stock, category, origin }: ProductListFilters) {
  const appliedQuery = useDebouncedValue(query, 250);
  const overview = useSupplyOverview();
  const supply = overview.data?.enabled ? overview.data : null;
  const shownOrigin = supply ? origin : "all";
  const categories = useQuery({ queryKey: ["store-categories"], queryFn: loadCategories });
  const products = useInfiniteQuery({
    queryKey: ["store-inventory", appliedQuery, stock, category, shownOrigin],
    queryFn: ({ pageParam }) =>
      loadProducts({ query: appliedQuery, stock, category, origin: shownOrigin, cursor: pageParam }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.nextCursor ?? undefined,
  });
  const refresh = () => Promise.all([categories.refetch(), products.refetch()]);
  // Цены и остатки поставщиков меняются без событий для магазина, поэтому с трансляцией список сверяется сам.
  useLiveData(["inventory"], refresh, supply ? { intervalMs: LIVE_FALLBACK_MS } : undefined);

  const first = products.data?.pages[0];
  return {
    supply,
    products,
    items: products.data?.pages.flatMap((page) => page.items) ?? [],
    totals: first?.totals ?? EMPTY_TOTALS,
    totalCount: first?.totalCount ?? 0,
    categories: categories.data ?? [],
    refresh,
  };
}
