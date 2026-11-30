import { toast } from "sonner";

import {
  blockConversation,
  deleteMessages,
  editMessage,
  patchConversation,
  pinMessage,
  reactToMessage,
  readConversation,
} from "../api/messaging-api";
import type { Message } from "../domain/types";
import { readChat } from "./actions";
import { mergeMessage, removeMessages, withConversation } from "./merge";
import { forwardContent } from "./send";
import type { GetMessenger, SetMessenger } from "./state";
import { conversationOf, messageOf } from "./wire";

export function react(set: SetMessenger, get: GetMessenger, chatId: string, messageId: string, emoji: string): void {
  set((state) => ({
    chats: state.chats.map((chat) =>
      chat.id === chatId ? { ...chat, messages: chat.messages.map((item) => toggle(item, messageId, emoji)) } : chat,
    ),
  }));
  void reactToMessage(chatId, messageId, emoji)
    .then((row) => {
      const stored = messageOf(row);
      set((state) => ({ chats: mergeMessage(state.chats, chatId, stored, state.activeId) }));
    })
    .catch(() => void readChat(set, get, chatId));
}

export function pin(set: SetMessenger, get: GetMessenger, chatId: string, messageId: string): void {
  void pinMessage(chatId, messageId)
    .then((row) => {
      set((state) => ({ chats: withConversation(state.chats, conversationOf(row)) }));
      const pinned = row.pinned_message_ids ?? (row.pinned_message_id ? [row.pinned_message_id] : []);
      toast.success(pinned.includes(messageId) ? "Сообщение закреплено" : "Сообщение откреплено");
    })
    .catch(() => void readChat(set, get, chatId));
}

export function edit(set: SetMessenger, get: GetMessenger, chatId: string, messageId: string, text: string): void {
  void editMessage(chatId, messageId, text)
    .then((row) => {
      const stored = messageOf(row);
      set((state) => ({ chats: mergeMessage(state.chats, chatId, stored, state.activeId) }));
    })
    .catch((error: unknown) => {
      toast.error("Сообщение не изменено", { description: String(error) });
      void readChat(set, get, chatId);
    });
}

export function remove(set: SetMessenger, get: GetMessenger, chatId: string, ids: string[]): void {
  set((state) => ({ chats: removeMessages(state.chats, chatId, ids) }));
  void deleteMessages(chatId, ids).catch((error: unknown) => {
    toast.error("Сообщение не удалено", { description: String(error) });
    void readChat(set, get, chatId);
  });
}

export function forward(
  set: SetMessenger,
  get: GetMessenger,
  sourceChatId: string,
  ids: string[],
  targetChatId: string,
): void {
  forwardContent(set, get, sourceChatId, ids, targetChatId);
}

export function togglePin(set: SetMessenger, get: GetMessenger, id: string): void {
  const chat = get().chats.find((item) => item.id === id);
  if (!chat) return;
  void patchConversation(id, { pinned: !chat.pinned }).then((row) => {
    set((state) => ({ chats: withConversation(state.chats, conversationOf(row)) }));
  });
}

export function toggleBlock(set: SetMessenger, get: GetMessenger, id: string): void {
  const chat = get().chats.find((item) => item.id === id);
  if (!chat) return;
  void blockConversation(id, !chat.blocked).then((row) => {
    set((state) => ({ chats: withConversation(state.chats, conversationOf(row)) }));
  });
}

export function removeChat(set: SetMessenger, get: GetMessenger, id: string): void {
  void patchConversation(id, { hidden: true }).catch(() => undefined);
  set((state) => {
    const chats = state.chats.filter((chat) => chat.id !== id);
    return {
      chats,
      activeId: state.activeId === id ? (chats[0]?.id ?? "") : state.activeId,
    };
  });
}

function toggle(message: Message, messageId: string, emoji: string): Message {
  if (message.id !== messageId) return message;
  const reactions = { ...(message.reactions ?? {}) };
  let mine = message.myReaction;
  if (mine === emoji) {
    reactions[emoji] = Math.max(0, (reactions[emoji] ?? 1) - 1);
    mine = undefined;
  } else {
    if (mine) reactions[mine] = Math.max(0, (reactions[mine] ?? 1) - 1);
    reactions[emoji] = (reactions[emoji] ?? 0) + 1;
    mine = emoji;
  }
  for (const key of Object.keys(reactions)) if (reactions[key] <= 0) delete reactions[key];
  return {
    ...message,
    reactions: Object.keys(reactions).length ? reactions : undefined,
    myReaction: mine,
  };
}
