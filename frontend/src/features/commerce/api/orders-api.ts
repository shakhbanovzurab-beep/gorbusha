import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";
import type { DocumentLinkRequest, SharedDocumentLink } from "@/lib/open-pdf";

import type { OrderStatus } from "../domain/orders";

export type OrderOut = components["schemas"]["OrderOut"];

const SUPPLIER = { "X-Portal-Role": "supplier" } as const;

export async function listOrders(): Promise<OrderOut[]> {
  const page = await dataOf(apiClient.GET("/v1/orders", { headers: SUPPLIER }));
  return page.items;
}

/** The account's orders, narrowed by the server to a number, a company or a comment. */
export async function searchOrders(q: string): Promise<OrderOut[]> {
  const page = await dataOf(
    apiClient.GET("/v1/orders", {
      headers: SUPPLIER,
      params: { query: { q: q.trim() } },
    }),
  );
  return page.items;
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
