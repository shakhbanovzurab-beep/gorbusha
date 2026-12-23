import type { StoreProduct } from "./product";

export type ProductDraft = Record<
  | "name"
  | "sku"
  | "supplierName"
  | "category"
  | "memory"
  | "color"
  | "country"
  | "purchasePrice"
  | "retailPrice"
  | "stock",
  string
>;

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

const numberOrNull = (value: string) => (value.trim() === "" ? null : Number(value));

/**
 * Черновик формы из карточки: пустые поля становятся пустыми строками. У объединённой позиции правится свой
 * остаток, а не корректировка: единицы поставщика магазину не принадлежат.
 */
export function draftOf(product: StoreProduct | null): ProductDraft {
  return {
    name: product?.name ?? "",
    sku: product?.sku ?? "",
    supplierName: product?.supplierName ?? "",
    category: product?.category ?? "",
    memory: product?.memory ?? "",
    color: product?.color ?? "",
    country: product?.country ?? "",
    purchasePrice: String(product?.purchasePrice ?? ""),
    retailPrice: String(product?.retailPrice ?? ""),
    stock: String(product?.supply ? product.supply.balance : (product?.stockAdjustment ?? 0)),
  };
}

export function inputOf(draft: ProductDraft, product: StoreProduct): ProductEditInput {
  const stock = Math.trunc(Number(draft.stock) || 0);
  return {
    name: draft.name.trim(),
    sku: draft.sku.trim(),
    supplierName: draft.supplierName.trim(),
    category: draft.category.trim(),
    memory: draft.memory.trim(),
    color: draft.color.trim(),
    country: draft.country.trim(),
    purchasePrice: numberOrNull(draft.purchasePrice),
    retailPrice: numberOrNull(draft.retailPrice),
    stockAdjustment: product.supply ? product.stockAdjustment + stock - product.supply.balance : stock,
  };
}
