import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import type { StockFilter } from "../domain/product";

export type ProductOut = components["schemas"]["StoreProductOut"];
export type ProductListOut = components["schemas"]["StoreProductList"];
export type StoreImportOut = components["schemas"]["StoreImportOut"];
export type StoreProductCategoryOut = components["schemas"]["StoreProductCategoryOut"];
export type StoreProductCategoryList = components["schemas"]["StoreProductCategoryList"];

const STORE = { "X-Portal-Role": "store" } as const;

export async function listProducts(filters: {
  query?: string;
  stock: StockFilter;
  category?: string;
  limit?: number;
  cursor?: string;
}): Promise<ProductListOut> {
  const query: Record<string, string | number> = {
    stock: filters.stock,
    limit: filters.limit ?? 100,
  };
  if (filters.query?.trim()) query.q = filters.query.trim();
  if (filters.category) query.category = filters.category;
  if (filters.cursor) query.cursor = filters.cursor;
  return dataOf(apiClient.GET("/v1/store/products", { headers: STORE, params: { query } }));
}

export async function listProductCategories(): Promise<StoreProductCategoryList> {
  return dataOf(apiClient.GET("/v1/store/product-categories", { headers: STORE }));
}

export async function createProductCategory(
  name: string,
  parentId: string | null = null,
): Promise<StoreProductCategoryOut> {
  return dataOf(
    apiClient.POST("/v1/store/product-categories", {
      headers: STORE,
      body: { name, parent_id: parentId },
    }),
  );
}

export async function renameProductCategory(name: string, newName: string): Promise<StoreProductCategoryOut> {
  return dataOf(
    apiClient.PATCH("/v1/store/product-categories", {
      headers: STORE,
      body: { name, new_name: newName },
    }),
  );
}

export async function moveProductCategory(name: string, parentId: string | null): Promise<StoreProductCategoryOut> {
  return dataOf(
    apiClient.PATCH("/v1/store/product-categories", {
      headers: STORE,
      body: { name, parent_id: parentId },
    }),
  );
}

export async function deleteProductCategory(name: string): Promise<void> {
  await dataOf(
    apiClient.DELETE("/v1/store/product-categories", {
      headers: STORE,
      params: { query: { name } },
    }),
  );
}

export async function bulkUpdateProductCategory(body: {
  name: string;
  markup_percent?: number;
  stock?: number;
  category?: string;
}): Promise<{ updated: number }> {
  return dataOf(apiClient.POST("/v1/store/product-categories/bulk", { headers: STORE, body }));
}

export async function createManualProduct(body: {
  sku: string;
  name: string;
  supplier_name: string;
  category: string;
  memory: string;
  color: string;
  country: string;
  purchase_price: number | null;
  retail_price: number | null;
  stock: number;
}): Promise<ProductOut> {
  return dataOf(apiClient.POST("/v1/store/products", { headers: STORE, body }));
}

export async function importProducts(uploadId: string, replace = false): Promise<StoreImportOut> {
  return dataOf(
    apiClient.POST("/v1/store/products/import", {
      headers: STORE,
      body: { upload_id: uploadId, replace },
    }),
  );
}

export async function importStatus(jobId: string): Promise<StoreImportOut> {
  return dataOf(
    apiClient.GET("/v1/store/products/imports/{job_id}", {
      headers: STORE,
      params: { path: { job_id: jobId } },
    }),
  );
}

export interface BulkRefOut {
  id?: string;
  product_id?: string;
}

export async function bulkUpdateProducts(body: {
  targets: BulkRefOut[];
  retail_price?: number | null;
  markup_percent?: number;
  stock?: number;
  stock_delta?: number;
  category?: string;
}): Promise<{ updated: number }> {
  return dataOf(apiClient.POST("/v1/store/products/bulk", { headers: STORE, body }));
}

export async function bulkDeleteProducts(targets: BulkRefOut[]): Promise<{ deleted: number }> {
  return dataOf(apiClient.POST("/v1/store/products/bulk/delete", { headers: STORE, body: { targets } }));
}

export async function setPurchaseSettings(
  productId: string,
  body: { retail_price: number | null; stock_adjustment: number; category: string },
): Promise<void> {
  await dataOf(
    apiClient.PUT("/v1/store/products/purchases/{product_id}", {
      headers: STORE,
      params: { path: { product_id: productId } },
      body,
    }),
  );
}

export async function updateProduct(
  productId: string,
  body: {
    name?: string;
    sku?: string;
    supplier_name?: string;
    category?: string;
    memory?: string;
    color?: string;
    country?: string;
    purchase_price?: number | null;
    retail_price?: number | null;
    stock_adjustment?: number;
    country_preferences?: Record<string, string | null>;
  },
): Promise<void> {
  await dataOf(
    apiClient.PATCH("/v1/store/products/{product_id}", {
      headers: STORE,
      params: { path: { product_id: productId } },
      body,
    }),
  );
}

export async function deleteProduct(productId: string): Promise<void> {
  await dataOf(
    apiClient.DELETE("/v1/store/products/{product_id}", {
      headers: STORE,
      params: { path: { product_id: productId } },
    }),
  );
}

export async function hidePurchaseProduct(productId: string): Promise<void> {
  await dataOf(
    apiClient.DELETE("/v1/store/products/purchases/{product_id}", {
      headers: STORE,
      params: { path: { product_id: productId } },
    }),
  );
}
