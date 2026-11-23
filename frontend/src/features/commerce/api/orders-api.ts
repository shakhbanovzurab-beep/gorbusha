import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import type { OrderStatus } from "../domain/orders";

export type OrderOut = components["schemas"]["OrderOut"];

const SUPPLIER = { "X-Portal-Role": "supplier" } as const;

export async function listOrders(): Promise<OrderOut[]> {
  const page = await dataOf(apiClient.GET("/v1/orders", { headers: SUPPLIER }));
  return page.items;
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
