import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

export type StorePriceListOut = components["schemas"]["StorePriceListOut"];
export type StorePriceListList = components["schemas"]["StorePriceListList"];
export type StorePriceListDetailOut = components["schemas"]["StorePriceListDetailOut"];
export type StorePriceListProductOut = components["schemas"]["StorePriceListProductOut"];

const STORE = { "X-Portal-Role": "store" } as const;

export async function listStorePriceLists(): Promise<StorePriceListList> {
  return dataOf(apiClient.GET("/v1/store/products/price-lists", { headers: STORE }));
}

export async function readStorePriceList(id: string): Promise<StorePriceListDetailOut> {
  return dataOf(
    apiClient.GET("/v1/store/products/price-lists/{price_list_id}", {
      headers: STORE,
      params: { path: { price_list_id: id } },
    }),
  );
}

export async function createStorePriceList(uploadId: string): Promise<StorePriceListOut> {
  return dataOf(
    apiClient.POST("/v1/store/products/price-lists", {
      headers: STORE,
      body: { upload_id: uploadId },
    }),
  );
}

export async function replaceStorePriceListFile(id: string, uploadId: string): Promise<StorePriceListOut> {
  return dataOf(
    apiClient.PUT("/v1/store/products/price-lists/{price_list_id}/file", {
      headers: STORE,
      params: { path: { price_list_id: id } },
      body: { upload_id: uploadId },
    }),
  );
}

export async function deleteStorePriceList(id: string): Promise<void> {
  await dataOf(
    apiClient.DELETE("/v1/store/products/price-lists/{price_list_id}", {
      headers: STORE,
      params: { path: { price_list_id: id } },
    }),
  );
}
