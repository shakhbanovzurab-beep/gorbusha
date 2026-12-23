import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";
import type { DocumentLinkRequest, SharedDocumentLink } from "@/lib/open-pdf";

import type { OrderStatus } from "../domain/orders";

export type OrderOut = components["schemas"]["OrderOut"];
export type OrderCounts = components["schemas"]["OrderCountsOut"];
export type OrderSummaryOut = components["schemas"]["OrderSummaryOut"];

/** Чем сужен список: любая из стадий, вторая сторона, текст; `cursor` — продолжение прошлой страницы. */
export interface OrdersQuery {
  readonly statuses?: readonly components["schemas"]["OrderStatus"][];
  readonly counterparty?: string | null;
  readonly text?: string;
  readonly cursor?: string | null;
}

const SUPPLIER = { "X-Portal-Role": "supplier" } as const;

/** Страница заказов, свежие первыми: вся история читается только по мере надобности. */
export async function listOrders(query: OrdersQuery = {}): Promise<components["schemas"]["OrderPageOut"]> {
  return dataOf(
    apiClient.GET("/v1/orders", {
      headers: SUPPLIER,
      params: {
        query: {
          status: query.statuses?.length ? [...query.statuses] : undefined,
          counterparty: query.counterparty ?? undefined,
          q: query.text?.trim() || undefined,
          cursor: query.cursor ?? undefined,
        },
      },
    }),
  );
}

/** Сколько заказов на каждой стадии: для счётчика в меню. */
export async function countOrders(): Promise<OrderCounts> {
  return dataOf(apiClient.GET("/v1/orders/counts", { headers: SUPPLIER }));
}

/** Вся история в числах: стадии, сумма и вторые стороны для фильтра. */
export async function orderSummary(): Promise<OrderSummaryOut> {
  return dataOf(apiClient.GET("/v1/orders/summary", { headers: SUPPLIER }));
}

/** The account's newest orders with this text, for the global search. */
export async function searchOrders(q: string): Promise<OrderOut[]> {
  return (await listOrders({ text: q })).items;
}

/** Ссылка на снимок накладной заказа, которую можно открыть и переслать 3 дня. */
export async function orderInvoiceLink(orderId: string, request: DocumentLinkRequest): Promise<SharedDocumentLink> {
  return dataOf(
    apiClient.POST("/v1/orders/{order_id}/invoice/link", {
      headers: SUPPLIER,
      params: { path: { order_id: orderId }, query: { short: request.short } },
    }),
  );
}

export async function transitionOrder(
  orderId: string,
  status: Exclude<OrderStatus, "cancelled"> | "cancelled",
): Promise<OrderOut> {
  return dataOf(
    apiClient.POST("/v1/orders/{order_id}/transition", {
      headers: SUPPLIER,
      params: { path: { order_id: orderId } },
      body: { status },
    }),
  );
}

export async function deleteOrder(orderId: string): Promise<void> {
  await dataOf(
    apiClient.DELETE("/v1/orders/{order_id}", {
      headers: SUPPLIER,
      params: { path: { order_id: orderId } },
    }),
  );
}

export async function deleteOrders(ids: string[]): Promise<{ deleted: number }> {
  return dataOf(apiClient.POST("/v1/orders/bulk/delete", { headers: SUPPLIER, body: { ids } }));
}

export async function transitionOrders(
  ids: string[],
  status: OrderStatus,
): Promise<{ updated: number; skipped: number }> {
  return dataOf(apiClient.POST("/v1/orders/bulk/transition", { headers: SUPPLIER, body: { ids, status } }));
}
