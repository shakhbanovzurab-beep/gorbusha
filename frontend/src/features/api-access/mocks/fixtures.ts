import { DEMO_PRODUCT_POOL } from "@/features/prices/data/demo-products";
import { SUPPLIER_DIRECTORY } from "@/features/store-catalog/data/suppliers";
import { DEMO_STORE_ORDERS } from "@/features/store-orders/data/demo-orders";

import type { ApiAccount } from "../domain/contract";

const SUPPLIER_IDS = ["sup-techno", "sup-smirnov", "sup-global"] as const;

/** Товары открытого API: позиции демо-прайсов с ценой, остатком и поставщиком. */
export const CATALOG = DEMO_PRODUCT_POOL.slice(0, 24).map((product, index) => {
  const offer = product.offers[0];
  const supplierId = SUPPLIER_IDS[index % SUPPLIER_IDS.length];
  const supplier = SUPPLIER_DIRECTORY.find((item) => item.id === supplierId);
  return {
    sku: offer?.sku ?? `SKU-${index + 1}`,
    name: `${product.brand} ${product.name}${product.storage ? ` ${product.storage}` : ""}`,
    brand: product.brand,
    price: offer?.price ?? 49_990 + index * 1_500,
    currency: "RUB",
    stock: offer?.stock ?? (index % 5 === 0 ? 0 : 3 + (index % 9)),
    supplier: { id: supplierId, name: supplier?.name ?? "Поставщик" },
    updated_at: "2026-11-21T10:12:00Z",
  };
});

export const ORDERS = DEMO_STORE_ORDERS.map((order) => ({
  id: order.id,
  number: order.number,
  supplier: { id: order.supplierId, name: order.supplierName },
  status: order.status,
  total: order.items.reduce((sum, item) => sum + item.price * item.quantity, 0),
  currency: "RUB",
  items: order.items.map((item) => ({ sku: item.sku, name: item.name, quantity: item.quantity, price: item.price })),
  created_at: new Date(order.createdAt).toISOString(),
}));

export const SUPPLIERS = SUPPLIER_DIRECTORY.map((supplier) => ({
  id: supplier.id,
  name: supplier.name,
  city: supplier.city,
  rating: supplier.rating,
  delivery_days: supplier.deliveryDays,
  min_order: supplier.minOrder,
}));

export const STORES = [
  { id: "store-tehnomir", name: "ТехноМир", city: "Москва", orders_30d: 14, total_30d: 2_140_000 },
  { id: "store-cifra", name: "Цифра", city: "Казань", orders_30d: 8, total_30d: 940_000 },
  { id: "store-gadget", name: "Гаджет-Сити", city: "Екатеринбург", orders_30d: 5, total_30d: 610_000 },
];

/** Заказы видны каждой стороне по-своему: магазину — все его, поставщику — пришедшие ему. */
export const ordersFor = (account: ApiAccount) =>
  account === "store" ? ORDERS : ORDERS.filter((order) => order.supplier.id === "sup-techno");
