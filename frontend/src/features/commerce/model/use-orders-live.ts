"use client";

import { useEffect } from "react";

import { receiveChanges } from "@/lib/data-changes";

import { listenSupplierOrderEvents } from "../api/orders-events";

const ORDER_DOMAINS = ["orders", "analytics"] as const;
const ORDER_FRAMES = new Set(["order.created", "order.status_changed"]);

/**
 * Держит живой поток заказов поставщика, пока открыта панель: новый заказ и смена статуса у магазина — повод сразу
 * перечитать список заказов, счётчик в сайдбаре и сводку на месте. После разрыва — тоже: кадры разрыва потеряны.
 */
export function useOrdersLive() {
  useEffect(
    () =>
      listenSupplierOrderEvents(
        (frame) => {
          if (ORDER_FRAMES.has(frame.type)) receiveChanges(ORDER_DOMAINS);
        },
        () => receiveChanges(ORDER_DOMAINS),
      ),
    [],
  );
}
