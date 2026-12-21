"use client";

import { useEffect } from "react";

import { receiveChanges } from "@/lib/data-changes";

import { listenStoreOrderEvents } from "../api/orders-events";

const ORDER_DOMAINS = ["orders", "analytics"] as const;

/**
 * Держит живой поток заказов магазина, пока открыт экран закупок: изменение у поставщика — повод перечитать заказы,
 * счётчики и сводку на месте. После разрыва — тоже: кадры разрыва потеряны.
 */
export function useStoreOrdersLive() {
  useEffect(
    () =>
      listenStoreOrderEvents(
        (frame) => {
          if (frame.type === "order.status_changed") receiveChanges(ORDER_DOMAINS);
        },
        () => receiveChanges(ORDER_DOMAINS),
      ),
    [],
  );
}
