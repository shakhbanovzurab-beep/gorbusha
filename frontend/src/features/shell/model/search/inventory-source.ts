import { listProducts } from "@/features/store-inventory/api/products-api";

import { productFamily } from "./product-family";
import type { GlobalSource } from "./types";

/** «Мои товары» allows at most this many rows on the first page; wide enough to rank variants. */
const PRODUCT_CANDIDATES = 100;

/** The store's own assortment: bought goods and manual items with their stock and prices. */
export function storeInventorySource(): GlobalSource {
  return {
    id: "inventory",
    search: async (query) => {
      const page = await listProducts({ query, stock: "all", limit: PRODUCT_CANDIDATES });
      return page.items.map((row) => ({
        id: `${row.source}:${row.product_id ?? row.id ?? row.sku}`,
        source: "inventory" as const,
        title: row.name,
        subtitle: [row.supplier_name, row.category].filter(Boolean).join(" · ") || undefined,
        snippet: [row.sku, row.memory, row.color, row.country].filter(Boolean).join(" · ") || undefined,
        href: `/store/my-products?q=${encodeURIComponent(row.name)}`,
        family: productFamily(row.name, ""),
        at: row.updated_at ?? undefined,
      }));
    },
  };
}
