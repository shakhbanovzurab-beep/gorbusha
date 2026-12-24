import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

type Schemas = components["schemas"];
export type ProductSupplyOut = Schemas["ProductSupplyOut"];
export type SupplyOverviewOut = Schemas["SupplyOverviewOut"];
export type SupplyGoodOut = Schemas["SupplyGoodOut"];
export type SupplyGoodListOut = Schemas["SupplyGoodList"];
export type SupplyNeedListOut = Schemas["SupplyNeedList"];
export type SupplyPatchIn = Schemas["SupplyPatchIn"];
export type SupplyDecisionIn = Schemas["SupplyDecisionIn"];
export type SupplyShelfListOut = Schemas["SupplyShelfList"];
export type SupplyShelfMoveIn = Schemas["SupplyShelfMoveIn"];

const STORE = { "X-Portal-Role": "store" } as const;

export const supplyApi = {
  overview: (): Promise<SupplyOverviewOut> => dataOf(apiClient.GET("/v1/store/supply", { headers: STORE })),
  change: (body: SupplyPatchIn): Promise<SupplyOverviewOut> =>
    dataOf(apiClient.PATCH("/v1/store/supply", { headers: STORE, body })),
  goods: (query: {
    q: string;
    view: "all" | "overlaps" | "shown" | "hidden";
    supplier_id?: string;
    cursor?: string;
  }): Promise<SupplyGoodListOut> =>
    dataOf(apiClient.GET("/v1/store/supply/goods", { headers: STORE, params: { query } })),
  decide: (body: SupplyDecisionIn): Promise<{ updated: number }> =>
    dataOf(apiClient.POST("/v1/store/supply/goods/decisions", { headers: STORE, body })),
  shelf: (query: { q: string; unplaced: boolean; cursor?: string }): Promise<SupplyShelfListOut> =>
    dataOf(apiClient.GET("/v1/store/supply/categories", { headers: STORE, params: { query } })),
  file: (body: SupplyShelfMoveIn): Promise<{ updated: number }> =>
    dataOf(apiClient.POST("/v1/store/supply/categories/moves", { headers: STORE, body })),
  needs: (): Promise<SupplyNeedListOut> => dataOf(apiClient.GET("/v1/store/supply/needs", { headers: STORE })),
};
