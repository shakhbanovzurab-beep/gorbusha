"use client";

import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { useStoreDraftsStore } from "@/features/store-orders/model/store";
import { LIVE_FALLBACK_MS } from "@/hooks/use-live-data";
import { liveDomains } from "@/lib/api/query-domains";

import { type SupplyDecisionIn, type SupplyPatchIn, supplyApi } from "../api/supply-api";
import type { SupplyNeed, SupplyView } from "../domain/supply";
import { goodOf, needsOf, overviewOf } from "./supply-map";

const KEY = "store-supply";

/** Настройки трансляции и её размер; `enabled` решает, показывать ли её на экране вообще. */
export function useSupplyOverview() {
  return useQuery({
    queryKey: [KEY, "overview"],
    queryFn: async () => overviewOf(await supplyApi.overview()),
    meta: liveDomains("inventory"),
  });
}

/** Что купить по заказам покупателей. Продажа приходит и из бота, поэтому список сверяется по таймеру. */
export function useSupplyNeeds(enabled: boolean) {
  return useQuery({
    queryKey: [KEY, "needs"],
    queryFn: async () => needsOf(await supplyApi.needs()),
    enabled,
    refetchInterval: LIVE_FALLBACK_MS,
    meta: liveDomains("inventory", "orders", "sales"),
  });
}

export function useSupplyGoods(filters: { query: string; view: SupplyView; supplierId: string }) {
  return useInfiniteQuery({
    queryKey: [KEY, "goods", filters.query, filters.view, filters.supplierId],
    queryFn: async ({ pageParam }) => {
      const page = await supplyApi.goods({
        q: filters.query,
        view: filters.view,
        ...(filters.supplierId ? { supplier_id: filters.supplierId } : {}),
        ...(pageParam ? { cursor: pageParam } : {}),
      });
      return { items: page.items.map(goodOf), nextCursor: page.next_cursor, total: page.total };
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.nextCursor ?? undefined,
    meta: liveDomains("inventory"),
  });
}

/** Изменить трансляцию и перечитать всё, что от неё зависит: список, категории и закупку. */
function useSupplyWrite<T>(write: (input: T) => Promise<unknown>, failure: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: write,
    onSuccess: () =>
      Promise.all(
        [KEY, "store-inventory", "store-categories"].map((key) => client.invalidateQueries({ queryKey: [key] })),
      ),
    onError: (error) => toast.error(failure, { description: String(error) }),
  });
}

export const useSupplyChange = () =>
  useSupplyWrite((body: SupplyPatchIn) => supplyApi.change(body), "Не удалось изменить трансляцию");

export const useSupplyDecision = () =>
  useSupplyWrite((body: SupplyDecisionIn) => supplyApi.decide(body), "Не удалось изменить товар");

/** Положить закупку по заказам в текущий черновик; отправляет её человек. */
export function useDraftNeeds() {
  const client = useQueryClient();
  const load = useStoreDraftsStore((state) => state.load);
  const addItems = useStoreDraftsStore((state) => state.addItems);
  return useMutation({
    mutationFn: async (needs: SupplyNeed[]) => {
      // Открытый черновик может лежать только на сервере: без чтения рядом появился бы второй.
      await load();
      return addItems(
        needs
          .flatMap((need) => need.lines)
          .map((line) => ({
            productId: line.productId,
            productKey: line.productId,
            country: line.country,
            name: line.name,
            sku: null,
            price: line.price,
            quantity: line.quantity,
            supplierId: line.supplierId,
            supplierName: line.supplierName,
          })),
      );
    },
    onSuccess: () => client.invalidateQueries({ queryKey: [KEY, "needs"] }),
    onError: (error) => toast.error("Не удалось собрать закупку", { description: String(error) }),
  });
}
