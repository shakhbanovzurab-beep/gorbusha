import { apiClient } from "@/lib/api/app-client";
import { listenSseJson } from "@/lib/api/sse-stream";

const SUPPLIER = { "X-Portal-Role": "supplier" } as const;

export interface SupplierOrderFrame {
  type: string;
  order_id?: string;
  status?: string;
  payment?: string;
}

/** Слушает живые изменения статусов входящих заказов поставщика (`GET /v1/orders/events`). */
export function listenSupplierOrderEvents(
  onFrame: (frame: SupplierOrderFrame) => void,
  onReconnect: () => void,
): () => void {
  return listenSseJson(
    (signal) => apiClient.GET("/v1/orders/events", { headers: SUPPLIER, parseAs: "stream", signal }),
    onFrame,
    onReconnect,
  );
}
