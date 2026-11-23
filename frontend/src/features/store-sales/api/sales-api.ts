import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import type { SaleChannel, SalePeriod } from "../domain/sale";

export type SaleOut = components["schemas"]["SaleOut"];
export type SalePageOut = components["schemas"]["SalePageOut"];

const STORE = { "X-Portal-Role": "store" } as const;

export async function listSales(filters: {
  period: SalePeriod;
  channel?: Exclude<SaleChannel, "all"> | "all";
  query?: string;
  limit?: number;
  cursor?: string;
}): Promise<SalePageOut> {
  const query: Record<string, string | number> = {
    period: filters.period,
    limit: filters.limit ?? 100,
  };
  if (filters.channel && filters.channel !== "all") query.channel = filters.channel;
  if (filters.query?.trim()) query.q = filters.query.trim();
  if (filters.cursor) query.cursor = filters.cursor;
  return dataOf(apiClient.GET("/v1/sales", { headers: STORE, params: { query } }));
}
