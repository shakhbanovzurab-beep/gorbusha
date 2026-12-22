import { markRead } from "../api/messaging-api";
import type { Chat } from "../domain/types";
import { sendFrame } from "./live-socket";
import { changeChat } from "./merge";
import { chatOf, type GetMessenger, type SetMessenger } from "./state";

function tell(chatId: string, seq: number): void {
  // Квитанция только двигается вперёд, поэтому потерянную заменит следующая или повтор при подключении.
  if (!sendFrame({ type: "read", conversation_id: chatId, seq })) void markRead(chatId, seq).catch(() => undefined);
}

/**
 * Прочитать открытую беседу до новейшего сообщения. Лента зовёт это, только когда её низ на экране, а вкладка
 * видна: вторая цветная галочка у собеседника значит, что сообщение действительно видели.
 */
export function markSeen(set: SetMessenger, get: GetMessenger): void {
  const chat = chatOf(get, get().activeId);
  if (!chat?.loaded || document.visibilityState !== "visible") return;
  const seq = chat.messages.findLast((message) => message.seq !== undefined)?.seq ?? 0;
  if (seq <= chat.readSeq) return;
  set((state) => ({ chats: readUpTo(state.chats, chat.id, seq) }));
  tell(chat.id, seq);
}

/** Прочитано здесь или на другом устройстве этого аккаунта. */
export function readUpTo(chats: Chat[], chatId: string, seq: number): Chat[] {
  return changeChat(chats, chatId, (chat) => {
    if (seq <= chat.readSeq) return chat;
    const unread = chat.loaded
      ? chat.messages.filter((item) => item.from === "them" && (item.seq ?? 0) > seq).length
      : seq >= (chat.lastMessage?.seq ?? 0)
        ? 0
        : chat.unread;
    return { ...chat, readSeq: seq, unread };
  });
}

/** Прочтение ушло в сокет, который уже умирал: сервер о нём не знает, вкладка знает — сказать ещё раз. */
export function repeatRead(get: GetMessenger, fresh: readonly Chat[]): void {
  for (const incoming of fresh) {
    const known = chatOf(get, incoming.id);
    if (known && known.readSeq > incoming.readSeq) tell(known.id, known.readSeq);
  }
}
