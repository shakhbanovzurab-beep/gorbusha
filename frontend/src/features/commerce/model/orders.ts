import {
  deleteOrder,
  deleteOrders,
  listOrders,
  orderInvoicePdf,
  transitionOrder,
  transitionOrders,
} from "../api/orders-api";
import type { Order, OrderStatus } from "../domain/orders";
import { orderOf } from "./order-map";

export async function loadOrders(): Promise<Order[]> {
  return (await listOrders()).map(orderOf);
}

export async function moveOrder(id: string, status: OrderStatus): Promise<Order> {
  return orderOf(await transitionOrder(id, status));
}

export async function removeOrder(id: string): Promise<void> {
  await deleteOrder(id);
}

export async function removeOrders(ids: string[]): Promise<number> {
  return (await deleteOrders(ids)).deleted;
}

export async function moveOrders(ids: string[], status: OrderStatus): Promise<{ updated: number; skipped: number }> {
  return transitionOrders(ids, status);
}

export function loadOrderInvoice(orderId: string): Promise<Blob> {
  return orderInvoicePdf(orderId);
}
