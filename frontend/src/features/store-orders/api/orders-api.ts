import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import type { StoreOrderStatus } from "../domain/order";

export type DraftOut = components["schemas"]["DraftOut"];
export type DraftItemOut = components["schemas"]["DraftItemOut"];
export type OrderOut = components["schemas"]["OrderOut"];

const STORE = { "X-Portal-Role": "store" } as const;

export async function listDrafts(): Promise<DraftOut[]> {
  const page = await dataOf(apiClient.GET("/v1/drafts", { headers: STORE }));
  return page.items;
}

export async function createDraft(): Promise<DraftOut> {
  return dataOf(apiClient.POST("/v1/drafts", { headers: STORE }));
}

export async function addDraftItems(
  draftId: string,
  items: { supplier_id: string; product_id: string; quantity: number }[],
): Promise<DraftOut> {
  return dataOf(
    apiClient.POST("/v1/drafts/{draft_id}/items", {
      headers: STORE,
      params: { path: { draft_id: draftId } },
      body: { items },
    }),
  );
}

export async function setDraftQuantity(draftId: string, itemId: string, quantity: number): Promise<DraftOut> {
  return dataOf(
    apiClient.PATCH("/v1/drafts/{draft_id}/items/{item_id}", {
      headers: STORE,
      params: { path: { draft_id: draftId, item_id: itemId } },
      body: { quantity },
    }),
  );
}

export async function setDraftItemsQuantity(draftId: string, itemIds: string[], quantity: number): Promise<DraftOut> {
  return dataOf(
    apiClient.POST("/v1/drafts/{draft_id}/items/bulk/quantity", {
      headers: STORE,
      params: { path: { draft_id: draftId } },
      body: { ids: itemIds, quantity },
    }),
  );
}

export async function adjustDraftItemsQuantity(draftId: string, itemIds: string[], delta: number): Promise<DraftOut> {
  return dataOf(
    apiClient.POST("/v1/drafts/{draft_id}/items/bulk/adjust", {
      headers: STORE,
      params: { path: { draft_id: draftId } },
      body: { ids: itemIds, delta },
    }),
  );
}

export async function removeDraftItems(draftId: string, itemIds: string[]): Promise<DraftOut> {
  return dataOf(
    apiClient.POST("/v1/drafts/{draft_id}/items/bulk/delete", {
      headers: STORE,
      params: { path: { draft_id: draftId } },
      body: { ids: itemIds },
    }),
  );
}

export async function deleteDraft(draftId: string): Promise<void> {
  await dataOf(
    apiClient.DELETE("/v1/drafts/{draft_id}", {
      headers: STORE,
      params: { path: { draft_id: draftId } },
    }),
  );
}

export async function sendDraft(draftId: string): Promise<OrderOut[]> {
  const page = await dataOf(
    apiClient.POST("/v1/drafts/{draft_id}/send", {
      headers: STORE,
      params: { path: { draft_id: draftId } },
    }),
  );
  return page.items;
}

export async function listOrders(): Promise<OrderOut[]> {
  const page = await dataOf(apiClient.GET("/v1/orders", { headers: STORE }));
  return page.items;
}

/** The account's orders, narrowed by the server to a number, a company or a comment. */
export async function searchOrders(q: string): Promise<OrderOut[]> {
  const page = await dataOf(
    apiClient.GET("/v1/orders", {
      headers: STORE,
      params: { query: { q: q.trim() } },
    }),
  );
  return page.items;
}

export async function transitionOrder(orderId: string, status: Exclude<StoreOrderStatus, "draft">): Promise<OrderOut> {
  return dataOf(
    apiClient.POST("/v1/orders/{order_id}/transition", {
      headers: STORE,
      params: { path: { order_id: orderId } },
      body: { status },
    }),
  );
}

export async function cancelOrder(orderId: string): Promise<OrderOut> {
  return dataOf(
    apiClient.POST("/v1/orders/{order_id}/cancel", {
      headers: STORE,
      params: { path: { order_id: orderId } },
    }),
  );
}

export async function deleteOrder(orderId: string): Promise<void> {
  await dataOf(
    apiClient.DELETE("/v1/orders/{order_id}", {
      headers: STORE,
      params: { path: { order_id: orderId } },
    }),
  );
}

export async function deleteOrders(ids: string[]): Promise<{ deleted: number }> {
  return dataOf(apiClient.POST("/v1/orders/bulk/delete", { headers: STORE, body: { ids } }));
}

export async function transitionOrders(
  ids: string[],
  status: Exclude<StoreOrderStatus, "draft">,
): Promise<{ updated: number; skipped: number }> {
  return dataOf(apiClient.POST("/v1/orders/bulk/transition", { headers: STORE, body: { ids, status } }));
}
