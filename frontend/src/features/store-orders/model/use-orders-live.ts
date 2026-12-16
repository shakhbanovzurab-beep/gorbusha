"use client";

import { useEffect } from "react";

import { listenStoreOrderEvents } from "../api/orders-events";
import { isStoreOrderStatus, isStorePaymentStatus } from "../domain/order";
import { useStoreOrdersStore } from "./store";

/**
 * Держит живой поток статусов заказов магазина: изменение у поставщика сразу меняет строку в списке и карточке.
 * После разрыва перечитывает заказы, потому что кадры разрыва потеряны.
 */
export function useStoreOrdersLive() {
  const applyStatus = useStoreOrdersStore((state) => state.applyStatus);
  const load = useStoreOrdersStore((state) => state.load);
  useEffect(
    () =>
      listenStoreOrderEvents(
        (frame) => {
          if (frame.type !== "order.status_changed" || !frame.order_id) return;
          if (!isStoreOrderStatus(frame.status)) return;
          const payment = isStorePaymentStatus(frame.payment) ? frame.payment : undefined;
          applyStatus(frame.order_id, frame.status, payment);
        },
        () => {
          void load().catch(() => undefined);
        },
      ),
    [applyStatus, load],
  );
}
