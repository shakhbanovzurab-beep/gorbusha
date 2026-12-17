import { apiClient } from "@/lib/api/app-client";
import { listenSse } from "@/lib/api/sse-stream";

import { portalRole } from "./mail-api";

export type MailFrame = { type: string; message_id?: string; added?: number; changed?: number };

/**
 * Слушает живой поток почты аккаунта (`GET /v1/mail/events`). `onFrame` получает кадры, `onReconnect` — каждое
 * повторное подключение: кадры за время разрыва потеряны, поэтому вызывающий перечитывает данные. Возвращает отписку.
 */
export function listenMail(onFrame: (frame: MailFrame) => void, onReconnect: () => void): () => void {
  return listenSse(
    (signal) =>
      apiClient.GET("/v1/mail/events", {
        headers: { "X-Portal-Role": portalRole() },
        parseAs: "stream",
        signal,
      }),
    (event) => {
      const frame = frameOf(event.data);
      if (frame) onFrame(frame);
    },
    onReconnect,
  );
}

function frameOf(data: string): MailFrame | null {
  try {
    const parsed: unknown = JSON.parse(data);
    return parsed && typeof parsed === "object" && "type" in parsed ? (parsed as MailFrame) : null;
  } catch {
    return null;
  }
}
