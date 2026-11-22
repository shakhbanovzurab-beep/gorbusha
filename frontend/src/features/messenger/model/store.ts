import { create } from "zustand";

import { DEMO_CHATS } from "../data/demo-chats";
import type { Chat, Message, MessageContent } from "../domain/types";

interface MessengerState {
  chats: Chat[];
  activeId: string;
  select: (id: string) => void;
  send: (chatId: string, content: MessageContent, options?: { replyTo?: string }) => void;
  react: (chatId: string, messageId: string, emoji: string) => void;
  pinMessage: (chatId: string, messageId: string) => void;
  editMessage: (chatId: string, messageId: string, text: string) => void;
  deleteMessage: (chatId: string, messageId: string) => void;
  deleteMessages: (chatId: string, ids: string[]) => void;
  forwardMessages: (sourceChatId: string, ids: string[], targetChatId: string) => void;
  togglePin: (id: string) => void;
  toggleBlock: (id: string) => void;
  removeChat: (id: string) => void;
}

/** The messenger's chats in this browser session, ready for Telegram-like message actions. */
export const useMessengerStore = create<MessengerState>((set, get) => {
  const readLater = (chatId: string, id: string) => {
    window.setTimeout(() => {
      set((state) => ({
        chats: state.chats.map((chat) =>
          chat.id === chatId
            ? {
                ...chat,
                messages: chat.messages.map((message) => (message.id === id ? { ...message, read: true } : message)),
              }
            : chat,
        ),
      }));
    }, 1400);
  };

  return {
    chats: DEMO_CHATS.map((chat, index) => (index === 0 ? { ...chat, unread: 0 } : chat)),
    activeId: DEMO_CHATS[0]?.id ?? "",
    select: (id) =>
      set((state) => ({
        activeId: id,
        chats: state.chats.map((chat) => (chat.id === id ? { ...chat, unread: 0 } : chat)),
      })),
    send: (chatId, content, options) => {
      const id = crypto.randomUUID();
      set((state) => ({
        chats: state.chats.map((chat) => {
          if (chat.id !== chatId) return chat;
          const message = {
            ...content,
            id,
            from: "me",
            at: Date.now(),
            read: false,
            replyTo: options?.replyTo,
          } as Message;
          return { ...chat, messages: [...chat.messages, message] };
        }),
      }));
      readLater(chatId, id);
    },
    react: (chatId, messageId, emoji) =>
      set((state) => ({
        chats: state.chats.map((chat) =>
          chat.id === chatId
            ? {
                ...chat,
                messages: chat.messages.map((message) => {
                  if (message.id !== messageId) return message;
                  const reactions = { ...(message.reactions ?? {}) };
                  let myReaction = message.myReaction;
                  if (myReaction === emoji) {
                    reactions[emoji] = (reactions[emoji] ?? 1) - 1;
                    myReaction = undefined;
                  } else {
                    if (myReaction) reactions[myReaction] = Math.max(0, (reactions[myReaction] ?? 1) - 1);
                    reactions[emoji] = (reactions[emoji] ?? 0) + 1;
                    myReaction = emoji;
                  }
                  for (const key of Object.keys(reactions)) if (reactions[key] <= 0) delete reactions[key];
                  return { ...message, reactions: Object.keys(reactions).length ? reactions : undefined, myReaction };
                }),
              }
            : chat,
        ),
      })),
    pinMessage: (chatId, messageId) =>
      set((state) => ({
        chats: state.chats.map((chat) =>
          chat.id === chatId
            ? { ...chat, pinnedMessageId: chat.pinnedMessageId === messageId ? null : messageId }
            : chat,
        ),
      })),
    editMessage: (chatId, messageId, text) =>
      set((state) => ({
        chats: state.chats.map((chat) =>
          chat.id === chatId
            ? {
                ...chat,
                messages: chat.messages.map((message) =>
                  message.id === messageId && message.kind === "text" && Date.now() - message.at <= 3_600_000
                    ? { ...message, text, editedAt: Date.now() }
                    : message,
                ),
              }
            : chat,
        ),
      })),
    deleteMessage: (chatId, messageId) => get().deleteMessages(chatId, [messageId]),
    deleteMessages: (chatId, ids) => {
      const selected = new Set(ids);
      set((state) => ({
        chats: state.chats.map((chat) =>
          chat.id === chatId
            ? {
                ...chat,
                messages: chat.messages.filter((message) => !selected.has(message.id)),
                pinnedMessageId:
                  chat.pinnedMessageId && selected.has(chat.pinnedMessageId) ? null : chat.pinnedMessageId,
              }
            : chat,
        ),
      }));
    },
    forwardMessages: (sourceChatId, ids, targetChatId) => {
      const source = get().chats.find((chat) => chat.id === sourceChatId);
      if (!source) return;
      const selected = new Set(ids);
      const originals = source.messages.filter((message) => selected.has(message.id));
      const copies = originals.map(
        (message) =>
          ({
            ...message,
            id: crypto.randomUUID(),
            from: "me",
            at: Date.now(),
            read: false,
            replyTo: undefined,
            forwardedFrom: message.forwardedFrom ?? source.name,
            editedAt: undefined,
            reactions: undefined,
            myReaction: undefined,
          }) as Message,
      );
      set((state) => ({
        chats: state.chats.map((chat) =>
          chat.id === targetChatId ? { ...chat, messages: [...chat.messages, ...copies] } : chat,
        ),
      }));
      for (const copy of copies) readLater(targetChatId, copy.id);
    },
    togglePin: (id) =>
      set((state) => ({
        chats: state.chats.map((chat) => (chat.id === id ? { ...chat, pinned: !chat.pinned } : chat)),
      })),
    toggleBlock: (id) =>
      set((state) => ({
        chats: state.chats.map((chat) => (chat.id === id ? { ...chat, blocked: !chat.blocked } : chat)),
      })),
    removeChat: (id) =>
      set((state) => {
        const chats = state.chats.filter((chat) => chat.id !== id);
        return { chats, activeId: state.activeId === id ? (chats[0]?.id ?? "") : state.activeId };
      }),
  };
});
