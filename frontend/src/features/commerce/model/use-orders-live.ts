"use client";

import { useEffect } from "react";

import { receiveChanges } from "@/lib/data-changes";

import { listenSupplierOrderEvents } from "../api/orders-events";

const ORDER_DOMAINS = ["orders", "analytics"] as const;

/**
 * Держит живой поток заказов поставщика, пока открыт экран заказов: изменение у магазина — повод перечитать заказы,
 * счётчики и сводку на месте. После разрыва — тоже: кадры разрыва потеряны.
 */
export function useOrdersLive() {
  useEffect(
    () =>
      listenSupplierOrderEvents(
        (frame) => {
          if (frame.type === "order.status_changed") receiveChanges(ORDER_DOMAINS);
        },
        () => receiveChanges(ORDER_DOMAINS),
      ),
    [],
  );
}
