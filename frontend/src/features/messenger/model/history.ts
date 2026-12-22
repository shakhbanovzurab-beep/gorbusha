import { toast } from "sonner";

import { listMessages, listPinned, openConversation, readConversation } from "../api/messaging-api";
import { changeChat, withChat, withOlder } from "./merge";
import { chatOf, type GetMessenger, messageIn, type SetMessenger } from "./state";
import { loadNewest, syncChat } from "./sync";
import { conversationOf, messageOf } from "./wire";

const PAGE = 50;
const FAR_PAGE = 100;
// Дальше этого цитата или закреплённое не ищутся: 5000 сообщений вверх человек за раз не прочтёт.
const PAGES_TO_REACH = 50;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
// Одна подгрузка на беседу за раз: прокрутка шлёт событие много раз подряд.
const loading = new Map<string, Promise<void>>();
// Открывают беседы быстрее, чем отвечает сеть: на экран попадает последняя выбранная, а не последняя ответившая.
let openings = 0;

/** В адресе — id беседы или аккаунта собеседника: по второму беседа находится или создаётся. */
async function resolve(set: SetMessenger, get: GetMessenger, requested: string): Promise<string | null> {
  const known = get().chats.find((chat) => chat.id === requested || chat.accountId === requested);
  if (known) return known.id;
  if (!UUID.test(requested)) return null;
  // Беседа из уведомления может быть за пределами загруженного списка, поэтому сначала пробуем её id.
  const row = await readConversation(requested).catch(() => openConversation(requested));
  const chat = conversationOf(row);
  set((state) => ({ chats: withChat(state.chats, chat) }));
  return chat.id;
}

/** Показать беседу: поставить черту непрочитанного, догрузить историю и отметить прочитанной. */
export async function openChat(set: SetMessenger, get: GetMessenger, requested: string): Promise<string | null> {
  openings += 1;
  const opening = openings;
  let chatId: string | null;
  try {
    chatId = await resolve(set, get, requested);
  } catch (error) {
    toast.error("Не удалось открыть чат", { description: String(error) });
    return null;
  }
  if (chatId === null || opening !== openings) return chatId;
  const id = chatId;
  set((state) => ({
    activeId: id,
    chats: changeChat(state.chats, id, (chat) => ({ ...chat, dividerSeq: chat.unread > 0 ? chat.readSeq : null })),
  }));
  await reloadChat(set, get, id);
  return id;
}

/** История открытой беседы: новейшая страница в первый раз, дальше — только пропущенное. */
export async function reloadChat(set: SetMessenger, get: GetMessenger, chatId: string): Promise<void> {
  try {
    if (!chatOf(get, chatId)?.loaded) await loadNewest(set, get, chatId);
    await syncChat(set, get, chatId);
  } catch (error) {
    toast.error("Не удалось загрузить переписку", { description: String(error) });
  }
}

async function readOlder(set: SetMessenger, get: GetMessenger, chatId: string, limit: number): Promise<void> {
  const chat = chatOf(get, chatId);
  const oldest = chat?.messages[0]?.seq;
  if (!chat?.hasOlder || oldest === undefined) return;
  const page = await listMessages(chatId, { beforeSeq: oldest, limit });
  const older = page.items.map(messageOf);
  set((state) => ({
    chats: changeChat(state.chats, chatId, (now) => withOlder(now, older, Boolean(page.next_cursor))),
  }));
}

/** Read the page above the oldest loaded message. */
export function loadOlder(set: SetMessenger, get: GetMessenger, chatId: string, limit = PAGE): Promise<void> {
  const known = loading.get(chatId);
  if (known !== undefined) return known;
  const run = readOlder(set, get, chatId, limit).finally(() => loading.delete(chatId));
  loading.set(chatId, run);
  return run;
}

/** Догрузить историю вверх до сообщения: лента остаётся непрерывной, без дыр. */
export async function reachMessage(
  set: SetMessenger,
  get: GetMessenger,
  chatId: string,
  messageId: string,
  pages = PAGES_TO_REACH,
): Promise<boolean> {
  const chat = chatOf(get, chatId);
  if (messageIn(chat, messageId)) return true;
  if (!chat?.hasOlder || pages === 0) return false;
  await loadOlder(set, get, chatId, FAR_PAGE);
  return reachMessage(set, get, chatId, messageId, pages - 1);
}

/** Load the pinned messages for the strip, including pins outside the loaded history. */
export async function loadPinned(set: SetMessenger, chatId: string): Promise<void> {
  try {
    const pinnedMessages = (await listPinned(chatId)).map(messageOf);
    set((state) => ({ chats: changeChat(state.chats, chatId, (chat) => ({ ...chat, pinnedMessages })) }));
  } catch {
    // Полоса закреплённых появится при следующем открытии беседы.
  }
}
