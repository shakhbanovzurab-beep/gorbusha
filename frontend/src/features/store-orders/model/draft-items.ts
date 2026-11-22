import type { StoreOrder, StoreOrderItem } from "../domain/order";
import type { AddOrderItemInput } from "./store";

export const clampQuantity = (value: number) =>
  Math.max(1, Math.min(9999, Math.round(Number.isFinite(value) ? value : 1)));
export const clampPrice = (value: number) =>
  Math.max(0, Math.min(99_999_999, Math.round(Number.isFinite(value) ? value : 0)));

export const withSupplier = (order: StoreOrder, item: StoreOrderItem): StoreOrderItem => ({
  ...item,
  supplierId: item.supplierId ?? order.supplierId,
  supplierName: item.supplierName ?? order.supplierName,
});

export const normalizeSupplier = (order: StoreOrder, items: StoreOrderItem[]) => {
  const suppliers = new Map<string, string>();
  for (const item of items) {
    const filled = withSupplier(order, item);
    suppliers.set(filled.supplierId ?? order.supplierId, filled.supplierName ?? order.supplierName);
  }
  if (suppliers.size === 0) return { supplierId: order.supplierId, supplierName: order.supplierName };
  if (suppliers.size === 1) {
    const [supplierId, supplierName] = [...suppliers.entries()][0] ?? [order.supplierId, order.supplierName];
    return { supplierId, supplierName };
  }
  return { supplierId: "mixed", supplierName: "Несколько поставщиков" };
};

export const mergeItems = (order: StoreOrder, inputs: AddOrderItemInput[]): StoreOrderItem[] => {
  const items = order.items.map((item) => withSupplier(order, item));
  for (const input of inputs) {
    const quantity = clampQuantity(input.quantity);
    const existing = items.find(
      (item) =>
        (item.supplierId ?? order.supplierId) === input.supplierId &&
        (item.productKey ? item.productKey === input.productKey : item.name === input.name),
    );
    if (existing) {
      existing.quantity = clampQuantity(existing.quantity + quantity);
      continue;
    }
    items.push({
      id: crypto.randomUUID(),
      productKey: input.productKey,
      name: input.name,
      sku: input.sku,
      quantity,
      price: clampPrice(input.price),
      supplierId: input.supplierId,
      supplierName: input.supplierName,
    });
  }
  return items;
};

export const patchItems = (order: StoreOrder, items: StoreOrderItem[]): StoreOrder => ({
  ...order,
  ...normalizeSupplier(order, items),
  items,
});

export const draftIdOf = (orders: StoreOrder[]) => orders.find((order) => order.status === "draft")?.id ?? null;

/** A sent draft becomes one order per supplier; a single-supplier draft just changes status. */
export function splitDraft(
  state: { orders: StoreOrder[]; nextNumber: number },
  orderId: string,
): { orders: StoreOrder[]; nextNumber: number; activeDraftId: string | null; created: number } | null {
  const draft = state.orders.find((order) => order.id === orderId && order.status === "draft");
  if (!draft || draft.items.length === 0) return null;
  const expectedAt = Date.now() + 3 * 86_400_000;
  const groups = new Map<string, { name: string; items: StoreOrderItem[] }>();
  for (const item of draft.items.map((line) => withSupplier(draft, line))) {
    const supplierId = item.supplierId ?? draft.supplierId;
    const group = groups.get(supplierId) ?? { name: item.supplierName ?? draft.supplierName, items: [] };
    group.items.push(item);
    groups.set(supplierId, group);
  }

  if (groups.size <= 1) {
    const [supplierId, group] = [...groups.entries()][0] ?? [
      draft.supplierId,
      { name: draft.supplierName, items: draft.items },
    ];
    const orders = state.orders.map((order) =>
      order.id === orderId
        ? { ...order, supplierId, supplierName: group.name, status: "sent" as const, expectedAt }
        : order,
    );
    return { orders, nextNumber: state.nextNumber, activeDraftId: draftIdOf(orders), created: 1 };
  }

  let nextNumber = state.nextNumber;
  const sent: StoreOrder[] = [...groups.entries()].map(([supplierId, group]) => ({
    ...draft,
    id: crypto.randomUUID(),
    number: `ЗК-${nextNumber++}`,
    supplierId,
    supplierName: group.name,
    status: "sent" as const,
    expectedAt,
    items: group.items,
  }));
  const orders = [...sent, ...state.orders.filter((order) => order.id !== orderId)];
  return { orders, nextNumber, activeDraftId: draftIdOf(orders), created: sent.length };
}
