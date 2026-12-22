import { listConversations, readConversation } from "../api/messaging-api";
import type { Chat } from "../domain/types";
import { withChat } from "./merge";
import { repeatRead } from "./reading";
import type { GetMessenger, SetMessenger } from "./state";
import { syncChat } from "./sync";
import { conversationOf } from "./wire";

const CHATS_PER_PAGE = 100;

/** Прочитать список с начала: столько страниц, сколько вкладка уже показывает. */
async function readList(shown: number): Promise<{ chats: Chat[]; nextCursor: string | null }> {
  const chats: Chat[] = [];
  let cursor: string | null = null;
  do {
    const page = await listConversations(cursor ?? undefined);
    chats.push(...page.items.filter((row) => !row.hidden).map(conversationOf));
    cursor = page.next_cursor ?? null;
  } while (cursor !== null && chats.length < shown - CHATS_PER_PAGE + 1);
  return { chats, nextCursor: cursor };
}

/** Сверить список с сервером и догнать загруженные беседы: после обрыва связи или возврата на вкладку. */
export async function refreshChats(set: SetMessenger, get: GetMessenger): Promise<void> {
  const { chats, nextCursor } = await readList(get().chats.length);
  repeatRead(get, chats);
  const listed = new Set(chats.map((chat) => chat.id));
  set((state) => {
    // Список прочитан целиком — беседа, которой в нём нет, скрыта на другом устройстве.
    const kept =
      nextCursor === null
        ? state.chats.filter((chat) => listed.has(chat.id) || chat.id === state.activeId)
        : state.chats;
    return { chats: chats.reduce(withChat, kept), nextCursor };
  });
  await Promise.all(get().chats.map((chat) => syncChat(set, get, chat.id)));
}

/** Следующая страница списка бесед. */
export async function loadMoreChats(set: SetMessenger, get: GetMessenger): Promise<void> {
  const cursor = get().nextCursor;
  if (cursor === null) return;
  const page = await listConversations(cursor);
  if (get().nextCursor !== cursor) return;
  const chats = page.items.filter((row) => !row.hidden).map(conversationOf);
  set((state) => ({ chats: chats.reduce(withChat, state.chats), nextCursor: page.next_cursor ?? null }));
}

/** Перечитать одну беседу: она новая для вкладки или её состояние изменилось в другом месте. */
export async function refreshChat(set: SetMessenger, get: GetMessenger, chatId: string): Promise<void> {
  try {
    const row = await readConversation(chatId);
    set((state) => ({
      chats: row.hidden ? state.chats.filter((chat) => chat.id !== chatId) : withChat(state.chats, conversationOf(row)),
    }));
    await syncChat(set, get, chatId);
  } catch {
    // Следующее подключение перечитает список целиком.
  }
}
