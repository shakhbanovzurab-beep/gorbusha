import type { ProductOut } from "../api/products-api";
import {
  createManualProduct,
  deleteProduct,
  hidePurchaseProduct,
  listProducts,
  setPurchaseSettings,
  updateProduct,
} from "../api/products-api";
import type { ProductSource, StockFilter, StoreProduct } from "../domain/product";
import type { ProductEditInput } from "../domain/product-draft";
import type { OriginFilter } from "../domain/supply";
import { bulkEditProducts, bulkRemoveProducts } from "./bulk-products";
import { productSupplyOf } from "./supply-map";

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

export interface ProductPage {
  items: StoreProduct[];
  nextCursor: string | null;
  totalCount: number;
  totals: {
    count: number;
    units: number;
    /** Единицы у поставщиков: магазин их не покупал, в стоимость они не входят. */
    supplyUnits: number;
    purchaseValue: number;
    retailValue: number;
  };
}

export async function loadProducts(filters: {
  query: string;
  stock: StockFilter;
  category?: string;
  origin?: OriginFilter;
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
      supplyUnits: page.totals.supply_units,
      purchaseValue: Number(page.totals.purchase_value),
      retailValue: Number(page.totals.retail_value),
    },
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

export async function saveProduct(product: StoreProduct, body: ProductEditInput): Promise<void> {
  if (product.source === "supply") {
    // Показанная цена следует за поставщиком: закрепляется только та, которую человек изменил.
    const priced = body.retailPrice !== product.retailPrice;
    const moved = body.category !== product.category;
    if (!priced && !moved) return;
    await bulkEditProducts([product], {
      retailPriceSet: priced,
      retailPrice: body.retailPrice,
      markupPercent: null,
      stock: null,
      category: moved ? body.category : null,
    });
    return;
  }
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
  if (product.source === "supply") {
    await bulkRemoveProducts([product]);
    return;
  }
  if (!product.id) return;
  await deleteProduct(product.id);
}

/** Remove a row from «Мои товары»: manual items are deleted, bought ones are hidden, a supplier's good leaves the broadcast. */
export async function removeProductFromList(product: StoreProduct): Promise<void> {
  if (product.source === "purchase" && product.productId) {
    await hidePurchaseProduct(product.productId);
    return;
  }
  await removeProduct(product);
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
    supply: row.supply ? productSupplyOf(row.supply) : null,
    similarCountries: row.similar_countries ?? [],
  };
}
