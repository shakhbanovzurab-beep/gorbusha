import { apiClient } from "@/lib/api/app-client";
import { listenSseJson } from "@/lib/api/sse-stream";

const STORE = { "X-Portal-Role": "store" } as const;

export interface StoreOrderFrame {
  type: string;
  order_id?: string;
  status?: string;
  payment?: string;
}

/** Слушает живые изменения статусов заказов магазина (`GET /v1/orders/events`). */
export function listenStoreOrderEvents(onFrame: (frame: StoreOrderFrame) => void, onReconnect: () => void): () => void {
  return listenSseJson(
    (signal) => apiClient.GET("/v1/orders/events", { headers: STORE, parseAs: "stream", signal }),
    onFrame,
    onReconnect,
  );
}
