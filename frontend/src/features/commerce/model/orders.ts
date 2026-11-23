import { listOrders, transitionOrder } from "../api/orders-api";
import type { Order, OrderStatus } from "../domain/orders";
import { orderOf } from "./order-map";

export async function loadOrders(): Promise<Order[]> {
  return (await listOrders()).map(orderOf);
}

export async function moveOrder(id: string, status: OrderStatus): Promise<Order> {
  return orderOf(await transitionOrder(id, status));
}
