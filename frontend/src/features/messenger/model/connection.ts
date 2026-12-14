import { listMessages } from "../api/messaging-api";
import { handleFrame } from "./incoming";
import { setLiveSocket } from "./live-socket";
import { mergeHistory } from "./merge";
import { MessagingSocket } from "./socket";
import type { GetMessenger, SetMessenger } from "./state";
import { messageOf } from "./wire";

// Один сокет на вкладку: все беседы аккаунта приходят по нему без подписок.
let socket: MessagingSocket | null = null;
const TYPING_EVERY_MS = 3_000;
let lastTyping = { chatId: "", at: 0 };

/** The account's socket, created once; a drop is caught up from REST when it returns. */
export function connectedSocket(set: SetMessenger, get: GetMessenger, refresh: () => Promise<void>): MessagingSocket {
  socket ??= new MessagingSocket({
    frame: (frame) => {
      if (frame.type === "hello") {
        set({ accountId: String(frame.account_id ?? "") });
        return;
      }
      handleFrame(set, get, frame);
    },
    status: (open) => set({ connected: open }),
    resumed: () => void catchUp(set, get, refresh),
  });
  setLiveSocket(socket);
  return socket;
}

/** Close the socket when the person switches between the store and the supplier portal. */
export function closeSocket(): void {
  socket?.close();
  socket = null;
  setLiveSocket(null);
}

/** Tell the other side the person is typing, at most every three seconds per chat. */
export function sendTyping(chatId: string, now: number = Date.now()): void {
  if (lastTyping.chatId === chatId && now - lastTyping.at < TYPING_EVERY_MS) return;
  if (socket?.send({ type: "typing", conversation_id: chatId })) lastTyping = { chatId, at: now };
}

/** After a drop: re-read the list and fill the open chat's history after its last message. */
async function catchUp(set: SetMessenger, get: GetMessenger, refresh: () => Promise<void>): Promise<void> {
  await refresh();
  const chat = get().chats.find((item) => item.id === get().activeId);
  const last = chat?.messages.findLast((message) => message.seq !== undefined)?.seq;
  if (!chat || last === undefined) return;
  try {
    const page = await listMessages(chat.id, { afterSeq: last, limit: 100 });
    const loaded = page.items.map(messageOf);
    set((state) => ({ chats: mergeHistory(state.chats, chat.id, loaded) }));
  } catch {
    // Пропуск дочитается при следующем открытии беседы.
  }
}
