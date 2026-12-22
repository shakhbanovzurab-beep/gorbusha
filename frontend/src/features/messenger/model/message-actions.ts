import { toast } from "sonner";

import { ApiError } from "@/lib/api/errors";

import {
  blockConversation,
  deleteMessages,
  editMessage,
  patchConversation,
  pinMessage,
  reactToMessage,
} from "../api/messaging-api";
import type { Chat, Message } from "../domain/types";
import { changeChat, putMessages, removeMessages, withChat } from "./merge";
import { discardSend } from "./send";
import { chatOf, type GetMessenger, messageIn, type SetMessenger } from "./state";
import { noteRevision } from "./sync";
import { conversationOf, type MessageRow, messageOf } from "./wire";

const WORDS: Readonly<Record<string, string>> = {
  conversation_blocked: "Чат заблокирован",
  message_not_found: "Сообщение уже удалено",
  message_not_editable: "Изменить можно только своё сообщение не старше часа",
};

/** Почему действие не прошло, словами человека. */
function reasonOf(error: unknown): string {
  if (error instanceof ApiError) return WORDS[error.code ?? ""] ?? error.message;
  return "Нет соединения. Попробуйте ещё раз";
}

function change(set: SetMessenger, chatId: string, edit: (chat: Chat) => Chat): void {
  set((state) => ({ chats: changeChat(state.chats, chatId, edit) }));
}

function replace(set: SetMessenger, chatId: string, next: Message): void {
  change(set, chatId, (chat) => ({
    ...chat,
    messages: chat.messages.map((item) => (item.id === next.id ? next : item)),
  }));
}

/**
 * Показать правку сразу, затем заменить её ответом сервера. Отказ возвращает прежнее сообщение, если за это
 * время его не изменило что-то более новое.
 */
async function optimistically(
  set: SetMessenger,
  get: GetMessenger,
  chatId: string,
  next: Message,
  request: () => Promise<MessageRow>,
): Promise<void> {
  const before = messageIn(chatOf(get, chatId), next.id);
  if (!before) return;
  replace(set, chatId, next);
  try {
    const row = await request();
    change(set, chatId, (chat) => putMessages(chat, [messageOf(row)]));
    noteRevision(set, get, chatId, row.revision);
  } catch (error) {
    if (messageIn(chatOf(get, chatId), next.id)?.revision === before.revision) replace(set, chatId, before);
    throw error;
  }
}

export function react(set: SetMessenger, get: GetMessenger, chatId: string, messageId: string, emoji: string): void {
  const message = messageIn(chatOf(get, chatId), messageId);
  if (message?.seq === undefined) return;
  optimistically(set, get, chatId, toggled(message, emoji), () => reactToMessage(chatId, messageId, emoji)).catch(
    (error: unknown) => toast.error("Реакция не поставлена", { description: reasonOf(error) }),
  );
}

export function edit(set: SetMessenger, get: GetMessenger, chatId: string, messageId: string, text: string): void {
  const message = messageIn(chatOf(get, chatId), messageId);
  if (message?.kind !== "text" || message.text === text) return;
  const next: Message = { ...message, text, editedAt: Date.now() };
  optimistically(set, get, chatId, next, () => editMessage(chatId, messageId, text)).catch((error: unknown) =>
    toast.error("Сообщение не изменено", { description: reasonOf(error) }),
  );
}

export function remove(
  set: SetMessenger,
  get: GetMessenger,
  chatId: string,
  ids: string[],
  forEveryone: boolean,
): void {
  const selected = new Set(ids);
  const messages = chatOf(get, chatId)?.messages.filter((item) => selected.has(item.id)) ?? [];
  const stored = messages.filter((item) => item.seq !== undefined);
  // Неотправленного на сервере нет: его удаление — отмена отправки.
  for (const item of messages) if (item.seq === undefined) discardSend(set, get, chatId, item.clientId ?? item.id);
  if (stored.length === 0) return;
  const gone = stored.map((item) => item.id);
  change(set, chatId, (chat) => removeMessages(chat, gone));
  deleteMessages(chatId, gone, forEveryone).catch((error: unknown) => {
    change(set, chatId, (chat) => putMessages(chat, stored));
    toast.error("Сообщения не удалены", { description: reasonOf(error) });
  });
}

/** Ответ сервера — новые сведения о беседе; отказ говорится вслух, а не теряется. */
async function settle(set: SetMessenger, request: Promise<Parameters<typeof conversationOf>[0]>, failure: string) {
  try {
    const row = await request;
    set((state) => ({ chats: withChat(state.chats, conversationOf(row)) }));
    return row;
  } catch (error) {
    toast.error(failure, { description: reasonOf(error) });
    return null;
  }
}

export function pin(set: SetMessenger, chatId: string, messageId: string): void {
  // Итог виден в полосе закреплённых; говорить нужно только о неудаче.
  void settle(set, pinMessage(chatId, messageId), "Закреп не изменён");
}

export function togglePin(set: SetMessenger, get: GetMessenger, id: string): void {
  const chat = chatOf(get, id);
  if (chat) void settle(set, patchConversation(id, { pinned: !chat.pinned }), "Чат не закреплён");
}

export function toggleBlock(set: SetMessenger, get: GetMessenger, id: string): void {
  const chat = chatOf(get, id);
  if (chat) void settle(set, blockConversation(id, !chat.blocked), "Блокировка не изменена");
}

export function removeChat(set: SetMessenger, get: GetMessenger, id: string): void {
  const chat = chatOf(get, id);
  if (!chat) return;
  set((state) => ({
    chats: state.chats.filter((item) => item.id !== id),
    activeId: state.activeId === id ? "" : state.activeId,
  }));
  patchConversation(id, { hidden: true }).catch((error: unknown) => {
    set((state) => ({ chats: withChat(state.chats, chat) }));
    toast.error("Чат не удалён", { description: reasonOf(error) });
  });
}

/** Реакция одна на человека: та же снимается, другая заменяет прежнюю. */
function toggled(message: Message, emoji: string): Message {
  const counts = new Map(Object.entries(message.reactions ?? {}));
  const add = (key: string, by: number) => counts.set(key, (counts.get(key) ?? 0) + by);
  if (message.myReaction) add(message.myReaction, -1);
  const mine = message.myReaction === emoji ? undefined : emoji;
  if (mine) add(mine, 1);
  return { ...message, reactions: Object.fromEntries([...counts].filter(([, count]) => count > 0)), myReaction: mine };
}
