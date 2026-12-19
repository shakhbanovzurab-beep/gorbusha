import { searchOrders as searchSupplierOrders } from "@/features/commerce/api/orders-api";
import { CATEGORY_LABELS } from "@/features/products/model/category-labels";
import { SUPPLIER_STATUS_LABELS } from "@/features/store-catalog/domain/supplier";
import { listMarketSuppliers } from "@/features/store-catalog/model/market-api";
import { searchOrders as searchStoreOrders } from "@/features/store-orders/api/orders-api";
import { listSales } from "@/features/store-sales/api/sales-api";
import { listStores } from "@/features/stores/api/stores-api";
import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";
import { matchesSearch } from "@/lib/search/match";

import { CANDIDATE_HITS } from "./helpers";
import { storeInventorySource } from "./inventory-source";
import { productFamily } from "./product-family";
import type { GlobalHit, GlobalSource } from "./types";

type CatalogRow = components["schemas"]["CatalogRowOut"];
type CatalogPage = components["schemas"]["CatalogPageOut"];
type MarketPage = components["schemas"]["MarketPageOut"];

/** The market and catalogue limits allow at most one hundred rows per page. */
const PRODUCT_CANDIDATES = 100;

function matchedItems(
  items: readonly { name: string; sku?: string | null }[],
  query: string,
  fallback?: string,
): string | undefined {
  const names = [
    ...new Set(items.filter((item) => matchesSearch(query, [item.name, item.sku])).map((item) => item.name)),
  ];
  return names.length > 0 ? names.slice(0, 2).join(" · ") : (fallback ?? items[0]?.name);
}

function productHits(rows: CatalogRow[]): GlobalHit[] {
  return rows.map((row) => ({
    id: row.key,
    source: "products" as const,
    title: row.name,
    subtitle: [row.brand, row.category].filter(Boolean).join(" · ") || undefined,
    snippet: row.best_offer.sku ?? undefined,
    href: `/app/products?tab=catalog&q=${encodeURIComponent(row.name)}`,
    family: productFamily(row.name, row.brand),
    at: row.updated_at,
  }));
}

/** The supplier's own catalogue, its orders and the platform's stores. */
export function appCommerceSources(): GlobalSource[] {
  return [
    {
      id: "products",
      search: async (query) => {
        const page = await dataOf<CatalogPage>(
          apiClient.GET("/v1/catalog/products", {
            headers: { "X-Portal-Role": "supplier" },
            params: { query: { q: query, limit: PRODUCT_CANDIDATES } },
          }),
        );
        return productHits(page.items);
      },
    },
    {
      id: "orders",
      search: async (query) => {
        const orders = await searchSupplierOrders(query);
        return orders.map((order) => ({
          id: order.id,
          source: "orders" as const,
          title: `${order.number} · ${order.store_name}`,
          subtitle: [order.supplier_name, order.status].filter(Boolean).join(" · "),
          snippet: matchedItems(order.items, query, order.comment || undefined),
          href: "/app/orders",
          at: order.updated_at,
        }));
      },
    },
    {
      id: "stores",
      search: async (query) => {
        const page = await listStores(null, query, null);
        return page.items.map((store) => ({
          id: store.id,
          source: "stores" as const,
          title: store.name,
          subtitle: [store.city, store.phone].filter(Boolean).join(" · ") || undefined,
          href: `/app/stores?q=${encodeURIComponent(store.name)}`,
          at: store.registered_at ?? undefined,
        }));
      },
    },
  ];
}

/** The store's market, its purchases and its suppliers. */
export function storeCommerceSources(): GlobalSource[] {
  return [
    {
      id: "products",
      search: async (query) => {
        const page = await dataOf<MarketPage>(
          apiClient.GET("/v1/catalog/market", {
            headers: { "X-Portal-Role": "store" },
            params: { query: { q: query, limit: PRODUCT_CANDIDATES } },
          }),
        );
        return page.items.map((row) => ({
          id: row.listing_id,
          source: "products" as const,
          title: row.name,
          subtitle: [row.brand, row.supplier.name].filter(Boolean).join(" · "),
          snippet:
            row.offers
              ?.map((offer) => offer.sku)
              .filter((sku): sku is string => Boolean(sku))
              .slice(0, 2)
              .join(" · ") || undefined,
          href: `/store/products?q=${encodeURIComponent(row.name)}`,
          family: productFamily(row.name, row.brand),
          at: row.updated_at,
        }));
      },
    },
    storeInventorySource(),
    {
      id: "orders",
      search: async (query) => {
        const orders = await searchStoreOrders(query);
        return orders.map((order) => ({
          id: order.id,
          source: "orders" as const,
          title: `${order.number} · ${order.supplier_name}`,
          subtitle: order.status,
          snippet: matchedItems(order.items, query, order.comment || undefined),
          href: "/store/orders",
          at: order.updated_at,
        }));
      },
    },
    {
      id: "suppliers",
      search: async (query) => {
        const suppliers = await listMarketSuppliers();
        return suppliers
          .filter((supplier) =>
            matchesSearch(query, [
              supplier.name,
              supplier.city,
              supplier.contactName,
              supplier.phone,
              supplier.telegramUsername,
              SUPPLIER_STATUS_LABELS[supplier.status],
              ...supplier.categories.map(
                (category) => CATEGORY_LABELS[category as keyof typeof CATEGORY_LABELS] ?? category,
              ),
            ]),
          )
          .map((supplier) => ({
            id: supplier.id,
            source: "suppliers" as const,
            title: supplier.name,
            subtitle: [supplier.city, supplier.status].filter(Boolean).join(" · "),
            href: `/store/suppliers?q=${encodeURIComponent(supplier.name)}`,
            at: supplier.updatedAt ?? undefined,
          }));
      },
    },
    {
      id: "sales",
      search: async (query) => {
        const page = await listSales({ period: 0, query, limit: CANDIDATE_HITS });
        return page.items.map((sale) => ({
          id: sale.id,
          source: "sales" as const,
          title: `${sale.number} · ${sale.customer}`,
          subtitle: [sale.channel, sale.status].filter(Boolean).join(" · "),
          snippet: matchedItems(sale.items, query),
          href: "/store/sales",
          at: sale.occurred_at,
        }));
      },
    },
  ];
}
