"use client";

import { useQuery } from "@tanstack/react-query";

import { useLiveData } from "@/hooks/use-live-data";

import { cachedMarket, listMarket, marketChanged } from "./market-api";
import type { StoreProductRow } from "./products";

const KEY = ["store", "market"] as const;

/**
 * The market of the catalogue screen: the rows of the previous opening at once, the fresh ones in place of them,
 * and again after every change of the catalogue.
 */
export function useMarketRows() {
  const query = useQuery<StoreProductRow[]>({
    queryKey: KEY,
    queryFn: () => listMarket(),
    initialData: () => cachedMarket() ?? undefined,
    staleTime: 0,
    // Между открытиями строки хранит market-api — общий для каталога и справочника поставщиков.
    gcTime: 0,
    // Поэлементное сравнение тысяч строк дороже новой отрисовки: сервер и так отвечает 304 без изменений.
    structuralSharing: false,
  });
  const { refetch } = query;
  useLiveData(["catalog"], () => {
    marketChanged();
    return refetch();
  });
  return query;
}
