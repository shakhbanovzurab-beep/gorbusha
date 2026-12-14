import { listMessages } from "../api/messaging-api";
import { mergeHistory } from "./merge";
import type { GetMessenger, SetMessenger } from "./state";
import { messageOf } from "./wire";

const PAGE = 50;
// Одна подгрузка на беседу за раз: прокрутка шлёт событие много раз подряд.
const loading = new Set<string>();

/** Read the page above the oldest loaded message; false once the beginning is reached. */
export async function loadOlder(set: SetMessenger, get: GetMessenger, chatId: string): Promise<boolean> {
  const chat = get().chats.find((item) => item.id === chatId);
  const oldest = chat?.messages.find((message) => message.seq !== undefined)?.seq;
  if (!chat || oldest === undefined || oldest <= 1 || loading.has(chatId)) return false;
  loading.add(chatId);
  try {
    const page = await listMessages(chatId, { beforeSeq: oldest, limit: PAGE });
    const loaded = page.items.map(messageOf);
    set((state) => ({ chats: mergeHistory(state.chats, chatId, loaded) }));
    return page.next_cursor !== null && page.next_cursor !== undefined;
  } finally {
    loading.delete(chatId);
  }
}
