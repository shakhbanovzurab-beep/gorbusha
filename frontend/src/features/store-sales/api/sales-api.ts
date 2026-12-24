import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";
import type { DocumentLinkRequest, SharedDocumentLink } from "@/lib/open-pdf";

import type { SalePeriod, SaleStatus } from "../domain/sale";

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

/** Ссылка на снимок накладной продажи, которую можно открыть и переслать 3 дня. */
export async function saleInvoiceLink(saleId: string, request: DocumentLinkRequest): Promise<SharedDocumentLink> {
  return dataOf(
    apiClient.POST("/v1/sales/{sale_id}/invoice/link", {
      headers: STORE,
      params: { path: { sale_id: saleId }, query: { short: request.short } },
    }),
  );
}

export async function setSaleStatus(saleId: string, status: SaleStatus, reason: string): Promise<SaleOut> {
  return dataOf(
    apiClient.PATCH("/v1/sales/{sale_id}/status", {
      headers: STORE,
      params: { path: { sale_id: saleId } },
      body: { status, reason },
    }),
  );
}

/** Полный состав продажи: строка, которой нет в списке, удаляется; цену нового товара ставит сервер. */
export async function putSaleItems(saleId: string, body: components["schemas"]["SaleLinesIn"]): Promise<SaleOut> {
  return dataOf(
    apiClient.PUT("/v1/sales/{sale_id}/items", {
      headers: STORE,
      params: { path: { sale_id: saleId } },
      body,
    }),
  );
}

export async function deleteSale(saleId: string): Promise<void> {
  await dataOf(
    apiClient.DELETE("/v1/sales/{sale_id}", {
      headers: STORE,
      params: { path: { sale_id: saleId } },
    }),
  );
}

export async function bulkDeleteSales(ids: string[]): Promise<{ deleted: number }> {
  return dataOf(apiClient.POST("/v1/sales/bulk/delete", { headers: STORE, body: { ids } }));
}

export async function bulkSetSaleStatus(
  ids: string[],
  status: SaleStatus,
  reason: string,
): Promise<{ updated: number }> {
  return dataOf(apiClient.POST("/v1/sales/bulk/status", { headers: STORE, body: { ids, status, reason } }));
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
