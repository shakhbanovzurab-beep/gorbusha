import { declineCall } from "./call";
import { useCallStore } from "./call-state";

interface WorkerMessage {
  type?: string;
  id?: string;
  notification?: { call?: { phase?: string } | null };
}

/**
 * Service worker спрашивает открытый кабинет о звонке. Кабинет на связи позвонит сам, и системная карточка не
 * нужна; без связи он молчит, и карточку покажет система. Кнопку «Отклонить» на карточке исполняет тоже он.
 */
export function answerServiceWorker(connected: () => boolean): () => void {
  if (!("serviceWorker" in navigator)) return () => undefined;
  const answer = (event: MessageEvent<WorkerMessage | null>) => {
    const { type, id, notification } = event.data ?? {};
    const ack = () => event.ports[0]?.postMessage({ type: `${type}.ack` });
    if (type === "push.foreground" && notification?.call?.phase === "ringing") {
      if (connected()) ack();
      return;
    }
    if (type !== "call.decline") return;
    const { callId, status } = useCallStore.getState();
    if (callId !== id || status !== "incoming") return;
    declineCall();
    ack();
  };
  navigator.serviceWorker.addEventListener("message", answer);
  return () => navigator.serviceWorker.removeEventListener("message", answer);
}
