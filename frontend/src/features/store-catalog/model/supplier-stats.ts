import type { CatalogProduct } from "@/features/prices/domain/catalog";
import type { ProductCategory } from "@/features/prices/domain/categories";
import type { PriceList } from "@/features/prices/domain/contracts";

export interface SupplierStats {
  products: number;
  offers: number;
  priceLists: number;
  categories: { category: ProductCategory; count: number }[];
  minPrice: number | null;
  stock: number;
  updatedAt: string | null;
}

/** Everything the directory shows about one supplier, counted from the live catalogue. */
export function supplierStats(catalog: CatalogProduct[], lists: PriceList[], supplierId: string): SupplierStats {
  let products = 0;
  let offers = 0;
  let stock = 0;
  let minPrice: number | null = null;
  let updatedAt: string | null = null;
  const categories = new Map<ProductCategory, number>();

  for (const product of catalog) {
    const own = product.offers.filter((offer) => offer.supplierId === supplierId);
    if (own.length === 0) continue;
    products += 1;
    offers += own.length;
    categories.set(product.category, (categories.get(product.category) ?? 0) + 1);
    for (const offer of own) {
      if (minPrice === null || offer.price < minPrice) minPrice = offer.price;
      stock += offer.stock ?? 0;
      if (updatedAt === null || offer.uploadedAt > updatedAt) updatedAt = offer.uploadedAt;
    }
  }

  return {
    products,
    offers,
    priceLists: lists.filter((list) => list.supplier_id === supplierId).length,
    categories: [...categories.entries()]
      .map(([category, count]) => ({ category, count }))
      .sort((left, right) => right.count - left.count),
    minPrice,
    stock,
    updatedAt,
  };
}

export const supplierStatsMap = (catalog: CatalogProduct[], lists: PriceList[], supplierIds: string[]) =>
  Object.fromEntries(supplierIds.map((id) => [id, supplierStats(catalog, lists, id)]));

/** The catalogue products this supplier actually offers, cheapest offer first. */
export function supplierProducts(catalog: CatalogProduct[], supplierId: string) {
  return catalog
    .filter((product) => product.offers.some((offer) => offer.supplierId === supplierId))
    .toSorted((left, right) => {
      const leftPrice = left.offers.find((offer) => offer.supplierId === supplierId)?.price ?? 0;
      const rightPrice = right.offers.find((offer) => offer.supplierId === supplierId)?.price ?? 0;
      return leftPrice - rightPrice;
    });
}
