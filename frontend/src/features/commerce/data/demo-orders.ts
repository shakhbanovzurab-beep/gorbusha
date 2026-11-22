import type { Order } from "../domain/orders";
import { ORDERS_PART_ONE } from "./orders-part-1";
import { ORDERS_PART_TWO } from "./orders-part-2";

/** The demo order queue: eighteen orders from the shops. */
export const DEMO_ORDERS: Order[] = [...ORDERS_PART_ONE, ...ORDERS_PART_TWO];
