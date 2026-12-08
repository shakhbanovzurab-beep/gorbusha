import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import type { SalePeriod } from "../domain/sale";

export type SaleOut = components["schemas"]["SaleOut"];
export type SalePageOut = components["schemas"]["SalePageOut"];

const STORE = { "X-Portal-Role": "store" } as const;

export async function createManualSale(body: {
  customer: string;
  occurredAt: string | null;
  items: { sku: string; name: string; quantity: number; price: number; cost: number }[];
}): Promise<SaleOut> {
  return dataOf(
    apiClient.POST("/v1/sales/manual", {
      headers: STORE,
      body: {
        customer: body.customer,
        occurred_at: body.occurredAt,
        items: body.items.map((item) => ({
          sku: item.sku,
          name: item.name,
          quantity: item.quantity,
          price: item.price,
          cost: item.cost,
        })),
      },
    }),
  );
}

export async function listSales(filters: {
  period: SalePeriod;
  query?: string;
  limit?: number;
  cursor?: string;
}): Promise<SalePageOut> {
  const query: Record<string, string | number> = {
    period: filters.period,
    limit: filters.limit ?? 100,
  };
  if (filters.query?.trim()) query.q = filters.query.trim();
  if (filters.cursor) query.cursor = filters.cursor;
  return dataOf(apiClient.GET("/v1/sales", { headers: STORE, params: { query } }));
}
