import type { Chat, Message } from "../domain/types";
import { revokeAttachmentUrl } from "./upload";

/** Заменить одну беседу; список тот же, если беседа не изменилась, — тогда экран не перерисуется. */
export function changeChat(chats: Chat[], chatId: string, change: (chat: Chat) => Chat): Chat[] {
  const index = chats.findIndex((chat) => chat.id === chatId);
  if (index < 0) return chats;
  const next = change(chats[index]);
  return next === chats[index] ? chats : chats.with(index, next);
}

/** Номер новейшего сообщения, о котором знает вкладка. */
export function newestSeq(chat: Chat): number {
  return Math.max(chat.messages.findLast((item) => item.seq !== undefined)?.seq ?? 0, chat.lastMessage?.seq ?? 0);
}

/** Сохранённые — по номеру, неотправленные — после них, в порядке отправки. */
function inOrder(left: Message, right: Message): number {
  if (left.seq !== undefined && right.seq !== undefined) return left.seq - right.seq;
  if (left.seq === undefined && right.seq === undefined) return left.at - right.at;
  return left.seq === undefined ? 1 : -1;
}

/** Показанный файл остаётся тем же: новая подпись ссылки не заставляет браузер качать его заново. */
function keepingUrl(shown: Message, incoming: Message): Message {
  if (!("url" in shown) || !("url" in incoming) || shown.url === "" || shown.kind !== incoming.kind) return incoming;
  return { ...incoming, url: shown.url };
}

const isStale = (shown: Message, incoming: Message) => (shown.revision ?? 0) > (incoming.revision ?? 0);

/** Свой номер клиента ищется только среди своих: чужое сообщение не подменит наше неотправленное. */
function sameMessage(shown: Message, incoming: Message): boolean {
  if (shown.id === incoming.id) return true;
  return shown.from === incoming.from && incoming.clientId !== undefined && shown.clientId === incoming.clientId;
}

/**
 * Сообщения с сервера ложатся в беседу один раз: повтор отправки и эхо сокета — один пузырь. То, что старше
 * загруженного куска истории, не добавляется: между ним и куском осталась бы дыра.
 */
export function putMessages(chat: Chat, incoming: readonly Message[]): Chat {
  if (incoming.length === 0) return chat;
  const messages = [...chat.messages];
  const oldest = messages[0]?.seq ?? 0;
  let last = chat.lastMessage;
  let pinnedMessages = chat.pinnedMessages;
  for (const message of incoming) {
    const index = messages.findIndex((item) => sameMessage(item, message));
    if (index >= 0) {
      if (!isStale(messages[index], message)) messages[index] = keepingUrl(messages[index], message);
    } else if (message.seq === undefined || (chat.loaded && !(chat.hasOlder && message.seq < oldest))) {
      messages.push(message);
    }
    if (!last || sameMessage(last, message) || inOrder(last, message) <= 0) last = message;
    if (pinnedMessages.some((item) => item.id === message.id && !isStale(item, message)))
      pinnedMessages = pinnedMessages.map((item) => (item.id === message.id ? keepingUrl(item, message) : item));
  }
  messages.sort(inOrder);
  const tail = messages.at(-1);
  return { ...chat, messages, pinnedMessages, lastMessage: tail && (!last || inOrder(last, tail) <= 0) ? tail : last };
}

/** Новейшая страница истории заменяет загруженное; неотправленные остаются на экране. */
export function withHistory(
  chat: Chat,
  page: { messages: readonly Message[]; hasOlder: boolean; revision: number },
): Chat {
  const unsent = chat.messages.filter((item) => item.seq === undefined);
  const fresh: Chat = {
    ...chat,
    messages: unsent,
    loaded: true,
    hasOlder: page.hasOlder,
    revision: page.revision,
    latestRevision: Math.max(chat.latestRevision, page.revision),
    lastMessage: unsent.at(-1),
  };
  return page.messages.length > 0 ? putMessages(fresh, page.messages) : fresh;
}

/** Страница выше загруженного куска. */
export function withOlder(chat: Chat, older: readonly Message[], hasOlder: boolean): Chat {
  return { ...putMessages({ ...chat, hasOlder: false }, older), hasOlder };
}

export function removeMessages(chat: Chat, ids: readonly string[]): Chat {
  const gone = new Set(ids);
  const messages = chat.messages.filter((item) => !gone.has(item.id));
  const lastGone = chat.lastMessage !== undefined && gone.has(chat.lastMessage.id);
  if (messages.length === chat.messages.length && !lastGone) return chat;
  for (const item of chat.messages) if (gone.has(item.id) && "url" in item) revokeAttachmentUrl(item.url);
  return {
    ...chat,
    messages,
    lastMessage: messages.at(-1) ?? (lastGone ? undefined : chat.lastMessage),
    pinnedMessageIds: chat.pinnedMessageIds.filter((id) => !gone.has(id)),
    pinnedMessages: chat.pinnedMessages.filter((item) => !gone.has(item.id)),
  };
}

/** Свежие сведения о беседе; загруженная история и её ревизия остаются прежними. */
export function withDetails(chat: Chat | undefined, incoming: Chat): Chat {
  if (!chat) return incoming;
  const newer = newestSeq(incoming) > newestSeq(chat) || !chat.lastMessage;
  const unsent = chat.messages.at(-1)?.seq === undefined ? chat.messages.at(-1) : undefined;
  return {
    ...incoming,
    messages: chat.messages,
    pinnedMessages: chat.pinnedMessages,
    loaded: chat.loaded,
    hasOlder: chat.hasOlder,
    revision: chat.revision,
    dividerSeq: chat.dividerSeq,
    latestRevision: Math.max(chat.latestRevision, incoming.latestRevision),
    readSeq: Math.max(chat.readSeq, incoming.readSeq),
    peerReadSeq: Math.max(chat.peerReadSeq, incoming.peerReadSeq),
    peerDeliveredSeq: Math.max(chat.peerDeliveredSeq, incoming.peerDeliveredSeq),
    // Прочитанное здесь сервер мог ещё не учесть в этом ответе.
    unread: incoming.readSeq < chat.readSeq && !newer ? chat.unread : incoming.unread,
    lastMessage: unsent ?? (chat.loaded && !newer ? chat.lastMessage : incoming.lastMessage),
  };
}

/** Положить беседу в список, обновив уже известную. */
export function withChat(chats: Chat[], incoming: Chat): Chat[] {
  const known = chats.some((chat) => chat.id === incoming.id);
  return known ? changeChat(chats, incoming.id, (chat) => withDetails(chat, incoming)) : [...chats, incoming];
}
