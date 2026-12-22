import { joinSocket, type SocketSeat } from "./account-socket";
import { handleFrame } from "./incoming";
import { setLiveSocket } from "./live-socket";
import { networkBack } from "./network";
import { refreshChats } from "./refresh";
import type { GetMessenger, SetMessenger } from "./state";

const TYPING_EVERY_MS = 3_000;
let seat: SocketSeat | null = null;
let lastTyping = { chatId: "", at: 0 };

/** Сесть к сокету аккаунта; после обрыва список и открытые беседы догоняют сервер. */
export function connectMessenger(set: SetMessenger, get: GetMessenger, accountId: string): void {
  disconnectMessenger();
  seat = joinSocket(accountId, {
    frame: (frame) => {
      if (frame.type === "hello") {
        set({ accountId: String(frame.account_id ?? ""), userId: String(frame.user_id ?? "") });
      } else handleFrame(set, get, frame);
    },
    status: (open) => set({ connected: open }),
    ready: () => {
      networkBack();
      // И в первый раз тоже: между чтением списка и подпиской сокета могло прийти сообщение.
      void refreshChats(set, get).catch(() => undefined);
    },
  });
  setLiveSocket(seat);
}

/** Освободить место, когда человек перешёл в другой портал. */
export function disconnectMessenger(): void {
  seat?.leave();
  seat = null;
  setLiveSocket(null);
}

/** Tell the other side the person is typing, at most every three seconds per chat. */
export function sendTyping(chatId: string, now: number = Date.now()): void {
  if (lastTyping.chatId === chatId && now - lastTyping.at < TYPING_EVERY_MS) return;
  if (seat?.send({ type: "typing", conversation_id: chatId })) lastTyping = { chatId, at: now };
}
