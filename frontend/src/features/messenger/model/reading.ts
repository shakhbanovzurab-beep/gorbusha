import { markRead } from "../api/messaging-api";
import { sendFrame } from "./live-socket";
import type { GetMessenger, SetMessenger } from "./state";

// Последнее отправленное прочтение по чату: одно и то же не уходит дважды.
const sent = new Map<string, number>();

/** Whether the person can see the open chat now: the tab is visible and the pane is on screen. */
function seeing(get: GetMessenger, chatId: string): boolean {
  return chatId !== "" && get().activeId === chatId && document.visibilityState === "visible";
}

/**
 * Tell the other side the open chat has been read up to its newest message. Only what is on
 * screen in a visible tab counts: the sender's second check means the message was really seen.
 */
export function markSeen(set: SetMessenger, get: GetMessenger, chatId: string): void {
  if (!seeing(get, chatId)) return;
  const chat = get().chats.find((item) => item.id === chatId);
  const seq = chat?.messages.findLast((message) => message.seq !== undefined)?.seq;
  if (!chat || seq === undefined || (sent.get(chatId) ?? 0) >= seq) return;
  sent.set(chatId, seq);
  if (chat.unread > 0) {
    set((state) => ({ chats: state.chats.map((item) => (item.id === chatId ? { ...item, unread: 0 } : item)) }));
  }
  if (!sendFrame({ type: "read", conversation_id: chatId, seq })) {
    void markRead(chatId, seq).catch(() => sent.delete(chatId));
  }
}
