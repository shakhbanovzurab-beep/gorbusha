import type { ProductCategory } from "@/features/prices/domain/categories";

/** One of the supplier's goods as the partner card lists it. */
export interface SupplierSheetProduct {
  key: string;
  name: string;
  category: ProductCategory;
  price: number;
  stock: number | null;
  sku: string | null;
}
