import { listChanges, listMessages } from "../api/messaging-api";
import type { Chat } from "../domain/types";
import { changeChat, putMessages, removeMessages, withHistory } from "./merge";
import { chatOf, type GetMessenger, type SetMessenger } from "./state";
import { messageOf } from "./wire";

const PAGE = 50;
const LONGEST_PAGE = 100;
// Пропущено больше — дешевле взять новейшую страницу заново, чем догонять по изменениям.
const PAGES_TO_CATCH_UP = 5;
const running = new Map<string, Promise<void>>();

const isBehind = (chat: Chat | undefined): chat is Chat =>
  chat !== undefined && chat.loaded && chat.revision < chat.latestRevision;

/** Прочитать новейшую страницу истории; непрочитанное помещается в неё целиком, если его не слишком много. */
export async function loadNewest(set: SetMessenger, get: GetMessenger, chatId: string): Promise<void> {
  const unread = chatOf(get, chatId)?.unread ?? 0;
  const page = await listMessages(chatId, { limit: Math.min(LONGEST_PAGE, Math.max(PAGE, unread + 20)) });
  const history = {
    messages: page.items.map(messageOf),
    hasOlder: Boolean(page.next_cursor),
    revision: page.revision,
  };
  set((state) => ({ chats: changeChat(state.chats, chatId, (chat) => withHistory(chat, history)) }));
}

/** Применить одну страницу изменений; true — сервер ждёт следующий запрос. */
async function applyChanges(set: SetMessenger, chat: Chat): Promise<boolean> {
  const changes = await listChanges(chat.id, chat.revision);
  const items = changes.items.map(messageOf);
  set((state) => ({
    chats: changeChat(state.chats, chat.id, (now) => ({
      ...removeMessages(putMessages(now, items), changes.deleted),
      revision: Math.max(now.revision, changes.revision),
      latestRevision: Math.max(now.latestRevision, changes.revision),
    })),
  }));
  return changes.more && changes.revision > chat.revision;
}

async function catchUp(set: SetMessenger, get: GetMessenger, chatId: string): Promise<void> {
  for (let page = 0; page < PAGES_TO_CATCH_UP; page += 1) {
    const chat = chatOf(get, chatId);
    if (!isBehind(chat)) return;
    const more = await applyChanges(set, chat);
    // Пока шёл запрос, мог прийти кадр с ещё более новой ревизией: тогда круг повторяется.
    if (!more && !isBehind(chatOf(get, chatId))) return;
  }
  await loadNewest(set, get, chatId);
}

/** Догнать сервер, если вкладка что-то пропустила. Один догон на беседу за раз. */
export function syncChat(set: SetMessenger, get: GetMessenger, chatId: string): Promise<void> {
  const known = running.get(chatId);
  if (known !== undefined) return known;
  if (!isBehind(chatOf(get, chatId))) return Promise.resolve();
  const run = catchUp(set, get, chatId)
    // Не вышло — отставание осталось видно по ревизиям: догонит следующий кадр или подключение.
    .catch(() => undefined)
    .finally(() => running.delete(chatId));
  running.set(chatId, run);
  return run;
}

/**
 * Кадр принёс ревизию. Следующая по порядку — вкладка в курсе всего; дальше следующей — между ними что-то
 * потерялось, и пропуск читается с сервера.
 */
export function noteRevision(set: SetMessenger, get: GetMessenger, chatId: string, revision: number): void {
  if (!Number.isFinite(revision)) return;
  set((state) => ({
    chats: changeChat(state.chats, chatId, (chat) => {
      if (revision <= chat.latestRevision && revision !== chat.revision + 1) return chat;
      return {
        ...chat,
        latestRevision: Math.max(chat.latestRevision, revision),
        revision: revision === chat.revision + 1 ? revision : chat.revision,
      };
    }),
  }));
  void syncChat(set, get, chatId);
}
