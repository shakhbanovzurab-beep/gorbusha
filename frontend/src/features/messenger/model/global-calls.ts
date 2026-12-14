import { currentAccount, listConversations } from "../api/messaging-api";
import { handleCallFrame, setCallAccount } from "./call-frames";
import { unlockRinging } from "./call-ring";
import { setCallFrameSender } from "./call-transport";
import { MessagingSocket } from "./socket";

/** Keeps call signalling alive on every cabinet page; returns the cleanup. */
export function connectGlobalCalls(): () => void {
  let alive = true;
  let socket: MessagingSocket | null = null;
  let names = new Map<string, string>();

  const unlock = () => unlockRinging();
  window.addEventListener("pointerdown", unlock, { once: true, passive: true });
  window.addEventListener("keydown", unlock, { once: true });

  const refresh = async () => {
    if (!alive) return;
    try {
      const page = await listConversations();
      if (!alive) return;
      names = new Map(page.items.map((row) => [row.id, row.counterpart.name]));
    } catch {
      // The call socket is an enhancement; REST and the messages page still work.
    }
  };

  void Promise.all([currentAccount(), listConversations()]).then(([account, page]) => {
    if (!alive) return;
    names = new Map(page.items.map((row) => [row.id, row.counterpart.name]));
    setCallAccount(account.account_id);
    socket = new MessagingSocket({
      frame: (frame) => {
        if (frame.type === "hello") {
          setCallAccount(String(frame.account_id ?? account.account_id));
          return;
        }
        if (String(frame.type).startsWith("call.")) {
          // Звонок по беседе без сообщений не в списке: имя приходит в самом кадре.
          const fallback = typeof frame.from_name === "string" && frame.from_name ? frame.from_name : undefined;
          handleCallFrame(frame, account.account_id, names.get(String(frame.conversation_id ?? "")) ?? fallback);
        }
      },
      status: () => undefined,
    });
    setCallFrameSender((frame) => socket?.send(frame));
    void socket.open(account.account_id);
  });

  const timer = window.setInterval(() => void refresh(), 30_000);
  return () => {
    alive = false;
    window.clearInterval(timer);
    window.removeEventListener("pointerdown", unlock);
    window.removeEventListener("keydown", unlock);
    socket?.close();
    setCallFrameSender(null);
    setCallAccount(null);
  };
}
