import type { Chat, Message } from "../domain/types";

import { revokeAttachmentUrl } from "./upload";

/** Put a message in its conversation once: a retried send and its socket echo are one bubble. */
export function mergeMessage(chats: Chat[], chatId: string, message: Message, activeId: string): Chat[] {
  return chats.map((chat) => {
    if (chat.id !== chatId) return chat;
    const byId = chat.messages.findIndex((item) => item.id === message.id);
    const byClient =
      message.clientId === undefined ? -1 : chat.messages.findIndex((item) => item.clientId === message.clientId);
    const index = byId >= 0 ? byId : byClient;
    if (index >= 0) revokeAttachmentUrl("url" in chat.messages[index] ? chat.messages[index].url : undefined);
    const messages =
      index >= 0
        ? chat.messages.map((item, position) => (position === index ? message : item))
        : [...chat.messages, message];
    const ordered = sortMessages(messages);
    const incoming = message.from === "them" && chat.id !== activeId;
    return {
      ...chat,
      messages: ordered,
      lastMessage: ordered.at(-1) ?? chat.lastMessage,
      unread: incoming ? chat.unread + 1 : chat.unread,
    };
  });
}

/** Older pages arrive before newer ones; sequence, then time, keeps the bubble order stable. */
function sortMessages(messages: Message[]): Message[] {
  return messages.toSorted((left, right) => {
    if (left.seq !== undefined && right.seq !== undefined) return left.seq - right.seq;
    return left.at - right.at;
  });
}

export function removeMessages(chats: Chat[], chatId: string, ids: string[]): Chat[] {
  const selected = new Set(ids);
  return chats.map((chat) => {
    if (chat.id !== chatId) return chat;
    for (const message of chat.messages)
      if (selected.has(message.id) && "url" in message) revokeAttachmentUrl(message.url);
    const messages = chat.messages.filter((message) => !selected.has(message.id));
    return {
      ...chat,
      messages,
      lastMessage: messages.at(-1) ?? chat.lastMessage,
      pinnedMessageId: chat.pinnedMessageId && selected.has(chat.pinnedMessageId) ? null : chat.pinnedMessageId,
      pinnedMessageIds: chat.pinnedMessageIds.filter((id) => !selected.has(id)),
    };
  });
}

export function markMessagesRead(chats: Chat[], chatId: string, seq: number): Chat[] {
  return chats.map((chat) =>
    chat.id === chatId
      ? {
          ...chat,
          messages: chat.messages.map((message) =>
            message.from === "me" && (message.seq ?? 0) <= seq ? { ...message, read: true } : message,
          ),
        }
      : chat,
  );
}

export function setPresence(chats: Chat[], accountId: string, online: boolean): Chat[] {
  return chats.map((chat) => (chat.accountId === accountId && chat.online !== online ? { ...chat, online } : chat));
}

export function setPinned(chats: Chat[], chatId: string, messageIds: string[]): Chat[] {
  return chats.map((chat) =>
    chat.id === chatId
      ? {
          ...chat,
          pinnedMessageIds: messageIds,
          pinnedMessageId: messageIds[0] ?? null,
        }
      : chat,
  );
}

/** Merge a history page loaded around a pinned message without touching its unread state. */
export function mergeHistory(chats: Chat[], chatId: string, loaded: Message[]): Chat[] {
  return chats.map((chat) => {
    if (chat.id !== chatId) return chat;
    const known = new Set(chat.messages.map((item) => item.id));
    const added = loaded.filter((item) => !known.has(item.id));
    if (added.length === 0) return chat;
    return { ...chat, messages: sortMessages([...chat.messages, ...added]) };
  });
}

/** Replace one conversation's metadata, keeping the history this tab already has. */
export function withConversation(chats: Chat[], incoming: Chat): Chat[] {
  const found = chats.find((chat) => chat.id === incoming.id);
  if (!found) return [...chats, incoming];
  return chats.map((chat) =>
    chat.id === incoming.id
      ? {
          ...incoming,
          messages: chat.messages,
          pinnedMessages: chat.pinnedMessages,
          lastMessage: chat.lastMessage ?? incoming.lastMessage,
        }
      : chat,
  );
}
