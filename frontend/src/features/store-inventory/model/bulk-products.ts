import { bulkDeleteProducts, bulkUpdateProducts } from "../api/products-api";
import type { StoreProduct } from "../domain/product";

export interface BulkProductRef {
  id?: string;
  productId?: string;
}

export interface BulkEditInput {
  retailPriceSet: boolean;
  retailPrice: number | null;
  markupPercent: number | null;
  stock: number | null;
  category: string | null;
}

function bulkRefs(products: StoreProduct[]): { id?: string; product_id?: string }[] {
  const refs: { id?: string; product_id?: string }[] = [];
  for (const product of products) {
    if (product.id) refs.push({ id: product.id });
    else if (product.productId) refs.push({ product_id: product.productId });
  }
  return refs;
}

export async function bulkEditProducts(products: StoreProduct[], edit: BulkEditInput): Promise<number> {
  const body: {
    targets: { id?: string; product_id?: string }[];
    retail_price?: number | null;
    markup_percent?: number;
    stock?: number;
    category?: string;
  } = { targets: bulkRefs(products) };
  if (edit.retailPriceSet) body.retail_price = edit.retailPrice;
  if (edit.markupPercent !== null) body.markup_percent = edit.markupPercent;
  if (edit.stock !== null) body.stock = edit.stock;
  if (edit.category !== null) body.category = edit.category;
  return (await bulkUpdateProducts(body)).updated;
}

export async function bulkRemoveProducts(products: StoreProduct[]): Promise<number> {
  return (await bulkDeleteProducts(bulkRefs(products))).deleted;
}

/** Applies one category action to a single row through the same bulk rules as selected products. */
export async function editProduct(
  product: StoreProduct,
  edit: { category?: string; markupPercent?: number; stock?: number },
): Promise<number> {
  return bulkEditProducts([product], {
    retailPriceSet: false,
    retailPrice: null,
    markupPercent: edit.markupPercent ?? null,
    stock: edit.stock ?? null,
    category: edit.category ?? null,
  });
}
