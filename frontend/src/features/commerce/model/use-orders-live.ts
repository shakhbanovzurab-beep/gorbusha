"use client";

import { useEffect, useRef } from "react";

import { listenSupplierOrderEvents } from "../api/orders-events";
import { isOrderStatus, isPaymentStatus, type OrderStatus, type PaymentStatus } from "../domain/orders";

/**
 * Держит живой поток статусов входящих заказов поставщика: изменение у магазина сразу меняет строку и карточку.
 * После разрыва перечитывает заказы, потому что кадры разрыва потеряны.
 */
export function useOrdersLive(
  onStatusChanged: (id: string, status: OrderStatus, payment?: PaymentStatus) => void,
  onReconnect: () => void,
) {
  const callbacks = useRef({ onStatusChanged, onReconnect });
  useEffect(() => {
    callbacks.current = { onStatusChanged, onReconnect };
  }, [onStatusChanged, onReconnect]);
  useEffect(
    () =>
      listenSupplierOrderEvents(
        (frame) => {
          if (frame.type !== "order.status_changed" || !frame.order_id) return;
          if (!isOrderStatus(frame.status)) return;
          const payment = isPaymentStatus(frame.payment) ? frame.payment : undefined;
          callbacks.current.onStatusChanged(frame.order_id, frame.status, payment);
        },
        () => callbacks.current.onReconnect(),
      ),
    [],
  );
}
