import { useMemo } from "react";

import { keepPreviousData, useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";

import { LIVE_FALLBACK_MS } from "@/hooks/use-live-data";
import { liveDomains } from "@/lib/api/query-domains";
import type { DocumentLinkRequest, SharedDocumentLink } from "@/lib/open-pdf";

import {
  deleteOrder,
  deleteOrders,
  listOrders,
  type OrderSummaryOut,
  orderInvoiceLink,
  orderSummary,
  transitionOrder,
  transitionOrders,
} from "../api/orders-api";
import type { Order, OrderStatus } from "../domain/orders";
import { FILTER_STATUSES, type OrderFilter } from "./order-filters";
import { orderOf } from "./order-map";

/** The counts and totals above the list, computed by the server. */
export type OrdersSummary = OrderSummaryOut;

const INCOMING_ORDERS = ["incoming-orders"] as const;
const LIVE_LIST = {
  meta: liveDomains("orders"),
  refetchInterval: LIVE_FALLBACK_MS,
  refetchOnWindowFocus: true,
} as const;

/** Входящие заказы вкладки, свежие первыми; следующая страница идёт за курсором сервера. */
export function useIncomingOrders(filter: OrderFilter, storeId: string | null, text: string) {
  const result = useInfiniteQuery({
    queryKey: [...INCOMING_ORDERS, "list", filter, storeId, text],
    queryFn: ({ pageParam }) =>
      listOrders({ statuses: FILTER_STATUSES[filter], counterparty: storeId, text, cursor: pageParam }),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next_cursor ?? null,
    placeholderData: keepPreviousData,
    ...LIVE_LIST,
  });
  const orders = useMemo(() => result.data?.pages.flatMap((page) => page.items.map(orderOf)) ?? [], [result.data]);
  return { ...result, orders };
}

/** Вся история в числах: стадии, сумма и магазины для фильтра. */
export function useIncomingSummary() {
  return useQuery({ queryKey: [...INCOMING_ORDERS, "summary"], queryFn: orderSummary, meta: liveDomains("orders") });
}

/** Перечитать список и числа после своего действия. */
export function useRefreshIncoming(): () => Promise<void> {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: INCOMING_ORDERS });
}

export async function moveOrder(id: string, status: OrderStatus): Promise<Order> {
  return orderOf(await transitionOrder(id, status));
}

export async function removeOrder(id: string): Promise<void> {
  await deleteOrder(id);
}

export async function removeOrders(ids: string[]): Promise<number> {
  return (await deleteOrders(ids)).deleted;
}

export async function moveOrders(ids: string[], status: OrderStatus): Promise<{ updated: number; skipped: number }> {
  return transitionOrders(ids, status);
}

export function loadOrderInvoice(orderId: string, request: DocumentLinkRequest): Promise<SharedDocumentLink> {
  return orderInvoiceLink(orderId, request);
}
