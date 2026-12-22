import { toast } from "sonner";

import type { MessageContent } from "../domain/types";

/** Определить место и отправить его; отказ объясняется тем же уведомлением. */
export function sendLocation(onSend: (content: MessageContent) => void): Promise<void> {
  const id = toast.loading("Определяем геопозицию…");
  return new Promise((resolve) => {
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        toast.dismiss(id);
        const accuracy = Math.round(coords.accuracy);
        onSend({ kind: "location", lat: coords.latitude, lon: coords.longitude, accuracy });
        resolve();
      },
      () => {
        toast.error("Геопозиция не определилась", { id, description: "Разрешите доступ к ней в настройках браузера" });
        resolve();
      },
      { enableHighAccuracy: true, timeout: 12_000 },
    );
  });
}
