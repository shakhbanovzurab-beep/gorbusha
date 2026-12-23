import { useMemo } from "react";

import { keepPreviousData, useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";

import { LIVE_FALLBACK_MS } from "@/hooks/use-live-data";
import { liveDomains } from "@/lib/api/query-domains";

import {
  cancelOrder,
  deleteOrders,
  listOrders,
  type OrderSummaryOut,
  orderSummary,
  transitionOrder,
  transitionOrders,
} from "../api/orders-api";
import { FILTER_STATUSES, type StoreOrder, type StoreOrderFilter, type StoreOrderStatus } from "../domain/order";
import { orderOf } from "./order-map";

/** The counts and totals above the list, computed by the server. */
export type OrdersSummary = OrderSummaryOut;

export type SentStatus = Exclude<StoreOrderStatus, "draft">;

const PURCHASES = ["store-orders"] as const;

/** Отправленные заказы вкладки, свежие первыми; следующая страница идёт за курсором сервера. */
export function usePurchases(filter: StoreOrderFilter, supplierId: string | null, text: string) {
  const result = useInfiniteQuery({
    queryKey: [...PURCHASES, "list", filter, supplierId, text],
    queryFn: ({ pageParam }) =>
      listOrders({
        statuses: filter === "draft" ? undefined : FILTER_STATUSES[filter],
        counterparty: supplierId,
        text,
        cursor: pageParam,
      }),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next_cursor ?? null,
    placeholderData: keepPreviousData,
    // На вкладке черновиков отправленных заказов нет: их хранит model/store.ts.
    enabled: filter !== "draft",
    meta: liveDomains("orders"),
    refetchInterval: LIVE_FALLBACK_MS,
    refetchOnWindowFocus: true,
  });
  const orders = useMemo(
    () => (filter === "draft" ? [] : (result.data?.pages.flatMap((page) => page.items.map(orderOf)) ?? [])),
    [result.data, filter],
  );
  const more = filter !== "draft" && result.hasNextPage;
  return { ...result, orders, isPending: filter !== "draft" && result.isPending, hasNextPage: more };
}

/** Вся история закупок в числах: стадии, сумма и поставщики для фильтра. */
export function usePurchasesSummary() {
  return useQuery({ queryKey: [...PURCHASES, "summary"], queryFn: orderSummary, meta: liveDomains("orders") });
}

/** Перечитать список и числа после своего действия. */
export function useRefreshPurchases(): () => Promise<void> {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: PURCHASES });
}

export async function movePurchase(id: string, status: SentStatus): Promise<StoreOrder> {
  return orderOf(await (status === "cancelled" ? cancelOrder(id) : transitionOrder(id, status)));
}

export async function removePurchases(ids: string[]): Promise<number> {
  return ids.length > 0 ? (await deleteOrders(ids)).deleted : 0;
}

export function movePurchases(ids: string[], status: SentStatus): Promise<{ updated: number; skipped: number }> {
  return transitionOrders(ids, status);
}
