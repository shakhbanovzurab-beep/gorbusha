import { DEMO_ORDERS } from "@/features/commerce/data/demo-orders";
import { ORDER_STATUSES, type Order, orderTotal } from "@/features/commerce/domain/orders";
import { DEMO_PRICE_LISTS, DEMO_SUPPLIERS } from "@/features/prices/data/demo-prices";
import { DEMO_PRODUCTS } from "@/features/prices/data/demo-products";
import { buildCatalog, stockOf } from "@/features/prices/domain/catalog";
import { SUPPLIER_DIRECTORY } from "@/features/store-catalog/data/suppliers";
import { DEMO_STORE_ORDERS } from "@/features/store-orders/data/demo-orders";
import {
  STORE_ORDER_STATUSES,
  type StoreOrder,
  storeOrderTotal,
  storeOrderUnits,
} from "@/features/store-orders/domain/order";
import { DEMO_STORES } from "@/features/stores/data/demo-stores";

import type { DashboardPeriod, EcosystemReport, StatusRow } from "./ecosystem-types";

const DAY = 86_400_000;
const DAYS: Record<Exclude<DashboardPeriod, "all">, number> = { "7d": 7, "30d": 30, "90d": 90 };

const sum = <T>(rows: T[], value: (row: T) => number) => rows.reduce((total, row) => total + value(row), 0);

const inPeriod = (createdAt: number, since: number | null) => since === null || createdAt >= since;

function incomingStatuses(orders: Order[]): StatusRow[] {
  return ORDER_STATUSES.map((status) => {
    const rows = orders.filter((order) => order.status === status.key);
    return { key: status.key, label: status.label, count: rows.length, amount: sum(rows, orderTotal) };
  });
}

function purchaseStatuses(orders: StoreOrder[]): StatusRow[] {
  return STORE_ORDER_STATUSES.map((status) => {
    const rows = orders.filter((order) => order.status === status.key);
    return { key: status.key, label: status.label, count: rows.length, amount: sum(rows, storeOrderTotal) };
  });
}

/** One pass over the demo ecosystem: both order flows, the store base, suppliers and the live catalogue. */
export function ecosystemReport(period: DashboardPeriod, now = Date.now()): EcosystemReport {
  const since = period === "all" ? null : now - DAYS[period] * DAY;
  const incomingRows = DEMO_ORDERS.filter((order) => inPeriod(order.createdAt, since));
  const purchaseRows = DEMO_STORE_ORDERS.filter((order) => inPeriod(order.createdAt, since));

  const catalog = buildCatalog(DEMO_PRICE_LISTS, DEMO_PRODUCTS, DEMO_SUPPLIERS);
  let inStock = 0;
  let outOfStock = 0;
  let noStockData = 0;
  const categories = new Map<string, number>();
  for (const product of catalog) {
    const stock = stockOf(product);
    if (stock === null) noStockData += 1;
    else if (stock > 0) inStock += 1;
    else outOfStock += 1;
    categories.set(product.category, (categories.get(product.category) ?? 0) + 1);
  }

  const purchaseBySupplier = new Map<string, { amount: number; orders: number }>();
  for (const order of purchaseRows.filter((row) => row.status !== "cancelled")) {
    const current = purchaseBySupplier.get(order.supplierName) ?? { amount: 0, orders: 0 };
    purchaseBySupplier.set(order.supplierName, {
      amount: current.amount + storeOrderTotal(order),
      orders: current.orders + 1,
    });
  }

  return {
    period,
    since,
    stores: {
      total: DEMO_STORES.length,
      active: DEMO_STORES.filter((store) => store.status === "active").length,
      paused: DEMO_STORES.filter((store) => store.status === "paused").length,
      pending: DEMO_STORES.filter((store) => store.status === "pending").length,
      newInPeriod:
        since === null
          ? DEMO_STORES.length
          : DEMO_STORES.filter((store) => Date.parse(store.registeredAt) >= since).length,
      plans: [...new Set(DEMO_STORES.map((store) => store.plan))].map((plan) => ({
        plan,
        count: DEMO_STORES.filter((store) => store.plan === plan).length,
      })),
    },
    suppliers: {
      total: SUPPLIER_DIRECTORY.length,
      verified: SUPPLIER_DIRECTORY.filter((supplier) => supplier.status === "verified").length,
    },
    incoming: {
      count: incomingRows.length,
      units: sum(incomingRows, (order) => sum(order.items, (item) => item.quantity)),
      amount: sum(
        incomingRows.filter((order) => order.status !== "cancelled"),
        orderTotal,
      ),
      statuses: incomingStatuses(incomingRows),
      recent: incomingRows
        .toSorted((left, right) => right.createdAt - left.createdAt)
        .slice(0, 5)
        .map((order) => ({
          id: order.id,
          number: order.number,
          store: order.storeName,
          city: order.city,
          amount: orderTotal(order),
          status: order.status,
          createdAt: order.createdAt,
        })),
    },
    purchases: {
      count: purchaseRows.length,
      units: sum(purchaseRows, storeOrderUnits),
      amount: sum(
        purchaseRows.filter((order) => order.status !== "cancelled"),
        storeOrderTotal,
      ),
      statuses: purchaseStatuses(purchaseRows),
      recent: purchaseRows
        .toSorted((left, right) => right.createdAt - left.createdAt)
        .slice(0, 5)
        .map((order) => ({
          id: order.id,
          number: order.number,
          supplier: order.supplierName,
          amount: storeOrderTotal(order),
          status: order.status,
          createdAt: order.createdAt,
        })),
    },
    catalog: {
      products: catalog.length,
      inStock,
      outOfStock,
      noStockData,
      suppliers: new Set(catalog.flatMap((product) => product.offers.map((offer) => offer.supplierId))).size,
      averagePrice: catalog.length === 0 ? 0 : sum(catalog, (product) => product.best.price) / catalog.length,
      categories: [...categories.entries()]
        .map(([key, count]) => ({ key, count }))
        .toSorted((left, right) => right.count - left.count)
        .slice(0, 6),
    },
    topStores: DEMO_STORES.toSorted((left, right) => right.revenue - left.revenue)
      .slice(0, 5)
      .map((store) => ({
        id: store.id,
        name: store.name,
        city: store.city,
        plan: store.plan,
        status: store.status,
        orders: store.orders,
        revenue: store.revenue,
      })),
    topSuppliers: SUPPLIER_DIRECTORY.map((supplier) => ({
      id: supplier.id,
      name: supplier.name,
      city: supplier.city,
      rating: supplier.rating,
      deliveryDays: supplier.deliveryDays,
      products: catalog.filter((product) => product.offers.some((offer) => offer.supplierId === supplier.id)).length,
      orders: purchaseBySupplier.get(supplier.name)?.orders ?? 0,
      amount: purchaseBySupplier.get(supplier.name)?.amount ?? 0,
    }))
      .toSorted((left, right) => right.amount - left.amount || right.products - left.products)
      .slice(0, 4),
    attention: {
      newIncoming: incomingRows.filter((order) => order.status === "sent").length,
      drafts: purchaseRows.filter((order) => order.status === "draft").length,
      inTransit:
        purchaseRows.filter((order) => order.status === "shipped").length +
        incomingRows.filter((order) => order.status === "shipped").length,
      outOfStock,
      pausedStores: DEMO_STORES.filter((store) => store.status === "paused").length,
    },
  };
}
