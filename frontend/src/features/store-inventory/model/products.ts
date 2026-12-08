import { uploadPriceList } from "@/features/prices/api/prices-api";

import type { ProductOut } from "../api/products-api";
import {
  bulkDeleteProducts,
  bulkUpdateProducts,
  createManualProduct,
  createProductCategory,
  deleteProduct,
  importProducts,
  listProductCategories,
  listProducts,
  setPurchaseSettings,
  updateProduct,
} from "../api/products-api";
import type { ProductSource, StockFilter, StoreProduct } from "../domain/product";

export interface ManualProductInput {
  name: string;
  sku: string;
  supplierName: string;
  category: string;
  memory: string;
  color: string;
  country: string;
  purchasePrice: number | null;
  retailPrice: number | null;
  stock: number;
}

export interface ProductEditInput {
  name: string;
  sku: string;
  supplierName: string;
  category: string;
  memory: string;
  color: string;
  country: string;
  purchasePrice: number | null;
  retailPrice: number | null;
  stockAdjustment: number;
}

export interface ProductPage {
  items: StoreProduct[];
  nextCursor: string | null;
  totalCount: number;
  totals: {
    count: number;
    units: number;
    purchaseValue: number;
    retailValue: number;
  };
}

export async function loadProducts(filters: {
  query: string;
  stock: StockFilter;
  category?: string;
  cursor?: string;
}): Promise<ProductPage> {
  const page = await listProducts(filters);
  return {
    items: page.items.map(productOf),
    nextCursor: page.next_cursor ?? null,
    totalCount: page.total_count,
    totals: {
      count: page.totals.count,
      units: page.totals.units,
      purchaseValue: Number(page.totals.purchase_value),
      retailValue: Number(page.totals.retail_value),
    },
  };
}

export interface ProductCategory {
  name: string;
  products: number;
}

export async function loadCategories(): Promise<ProductCategory[]> {
  const page = await listProductCategories();
  return page.items;
}

export async function addCategory(name: string): Promise<ProductCategory> {
  return createProductCategory(name.trim());
}

export interface ProductImportSummary {
  created: number;
  updated: number;
  skipped: number;
  problems: { sheet: string; row: number; code: string }[];
}

export async function importPriceList(file: File): Promise<ProductImportSummary> {
  const uploadId = await uploadPriceList(file);
  const result = await importProducts(uploadId);
  return {
    created: result.created,
    updated: result.updated,
    skipped: result.skipped,
    problems: result.problems,
  };
}

export async function addManualProduct(body: {
  sku: string;
  name: string;
  supplierName: string;
  category: string;
  memory: string;
  color: string;
  country: string;
  purchasePrice: number | null;
  retailPrice: number | null;
  stock: number;
}): Promise<void> {
  await createManualProduct({
    sku: body.sku,
    name: body.name,
    supplier_name: body.supplierName,
    category: body.category,
    memory: body.memory,
    color: body.color,
    country: body.country,
    purchase_price: body.purchasePrice,
    retail_price: body.retailPrice,
    stock: body.stock,
  });
}

export async function saveProduct(
  product: StoreProduct,
  body: {
    name: string;
    sku: string;
    supplierName: string;
    category: string;
    memory: string;
    color: string;
    country: string;
    purchasePrice: number | null;
    retailPrice: number | null;
    stockAdjustment: number;
  },
): Promise<void> {
  if (product.source === "purchase" && product.productId) {
    await setPurchaseSettings(product.productId, {
      retail_price: body.retailPrice,
      stock_adjustment: body.stockAdjustment,
      category: body.category,
    });
    return;
  }
  if (!product.id) throw new Error("У товара нет записи для изменения");
  await updateProduct(product.id, {
    name: body.name,
    sku: body.sku,
    supplier_name: body.supplierName,
    category: body.category,
    memory: body.memory,
    color: body.color,
    country: body.country,
    purchase_price: body.purchasePrice,
    retail_price: body.retailPrice,
    stock_adjustment: body.stockAdjustment,
  });
}

export async function removeProduct(product: StoreProduct): Promise<void> {
  if (!product.id) return;
  await deleteProduct(product.id);
}

export function productOf(row: ProductOut): StoreProduct {
  return {
    id: row.id,
    productId: row.product_id,
    sku: row.sku,
    name: row.name,
    supplierName: row.supplier_name,
    category: row.category,
    memory: row.memory,
    color: row.color,
    country: row.country,
    purchasePrice: row.purchase_price === null ? null : Number(row.purchase_price),
    retailPrice: row.retail_price === null ? null : Number(row.retail_price),
    purchased: row.purchased,
    sold: row.sold,
    stockAdjustment: row.stock_adjustment,
    stock: row.stock,
    source: row.source as ProductSource,
    updatedAt: row.updated_at === null ? null : Date.parse(row.updated_at),
  };
}
