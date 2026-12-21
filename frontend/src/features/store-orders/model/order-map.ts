import type { DraftItemOut, DraftOut, OrderOut } from "../api/orders-api";
import type { StoreOrder, StoreOrderItem, StoreOrderStatus } from "../domain/order";

function number(value: string | number): number {
  return Number(value);
}

function itemOf(item: DraftItemOut | OrderOut["items"][number], supplierId: string): StoreOrderItem {
  return {
    id: item.id,
    productKey: item.product_id,
    name: item.name,
    sku: item.sku,
    quantity: item.quantity,
    price: number(item.price),
    supplierId: "supplier_id" in item ? item.supplier_id : supplierId,
    supplierName: "supplier_name" in item ? item.supplier_name : undefined,
  };
}

export function draftOf(draft: DraftOut): StoreOrder {
  const suppliers = new Map<string, string>();
  for (const item of draft.items) suppliers.set(item.supplier_id, item.supplier_name);
  const supplierId = suppliers.size === 1 ? ([...suppliers.keys()][0] ?? "mixed") : "mixed";
  const supplierName = suppliers.size === 1 ? ([...suppliers.values()][0] ?? "Новый заказ") : "Несколько поставщиков";
  return {
    id: draft.id,
    number: "Черновик",
    supplierId,
    supplierName,
    createdAt: Date.parse(draft.created_at),
    expectedAt: null,
    status: "draft",
    payment: draft.payment as StoreOrder["payment"],
    delivery: draft.delivery as StoreOrder["delivery"],
    items: draft.items.map((item) => ({
      ...itemOf(item, item.supplier_id),
      supplierId: item.supplier_id,
      supplierName: item.supplier_name,
    })),
    comment: draft.comment,
  };
}

export function orderOf(order: OrderOut): StoreOrder {
  return {
    id: order.id,
    number: order.number,
    supplierId: order.supplier_id,
    supplierName: order.supplier_name,
    supplierAvatarUrl: order.supplier_avatar_url ?? null,
    createdAt: Date.parse(order.created_at),
    expectedAt: order.expected_at === null ? null : Date.parse(order.expected_at),
    status: order.status as StoreOrderStatus,
    payment: order.payment as StoreOrder["payment"],
    delivery: order.delivery as StoreOrder["delivery"],
    items: order.items.map((item) => itemOf(item, order.supplier_id)),
    comment: order.comment,
  };
}

/** Выбранный черновик остаётся выбранным, пока он есть; иначе — первый черновик или ничего. */
export function keptDraftId(orders: readonly StoreOrder[], current: string | null): string | null {
  const drafts = orders.filter((order) => order.status === "draft");
  if (current !== null && drafts.some((order) => order.id === current)) return current;
  return drafts[0]?.id ?? null;
}
