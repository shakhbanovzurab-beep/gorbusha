import { create } from "zustand";

import { ensureConversation, focusMessage, initialize, loadPinned, readChat } from "./actions";
import { sendTyping } from "./connection";
import { loadOlder } from "./history";
import { refreshMediaLink } from "./media-links";
import { edit, forward, pin, react, remove, removeChat, toggleBlock, togglePin } from "./message-actions";
import { markSeen } from "./reading";
import { discardSend, retrySend, sendContent } from "./send";
import type { MessengerState } from "./state";
import { transcribe } from "./transcripts";

/** The live messenger: the API list and history, the socket's updates and optimistic sends. */
export const useMessengerStore = create<MessengerState>((set, get) => ({
  chats: [],
  activeId: "",
  status: "idle",
  role: null,
  connected: false,
  accountId: null,
  typingUntil: {},

  init: () => void initialize(set, get),
  ensureConversation: (requested) => void ensureConversation(set, get, requested),
  select: (id) => void readChat(set, get, id),
  send: (chatId, content, options) => sendContent(set, get, chatId, content, options),
  retry: (chatId, clientId) => retrySend(set, get, chatId, clientId),
  discard: (chatId, clientId) => discardSend(set, get, chatId, clientId),
  loadOlder: (chatId) => loadOlder(set, get, chatId),
  typing: (chatId) => sendTyping(chatId),
  leave: () => set({ activeId: "" }),
  seen: () => markSeen(set, get, get().activeId),
  transcribe: (chatId, messageId) => transcribe(set, get, chatId, messageId),
  refreshMedia: (chatId, messageId) => refreshMediaLink(set, get, chatId, messageId),
  react: (chatId, messageId, emoji) => react(set, get, chatId, messageId, emoji),
  pinMessage: (chatId, messageId) => pin(set, get, chatId, messageId),
  focusMessage: (chatId, message) => focusMessage(set, get, chatId, message),
  loadPinned: (chatId) => void loadPinned(set, get, chatId),
  editMessage: (chatId, messageId, text) => edit(set, get, chatId, messageId, text),
  deleteMessage: (chatId, messageId) => remove(set, get, chatId, [messageId]),
  deleteMessages: (chatId, ids) => remove(set, get, chatId, ids),
  forwardMessages: (sourceChatId, ids, targetChatId) => forward(set, get, sourceChatId, ids, targetChatId),
  togglePin: (id) => togglePin(set, get, id),
  toggleBlock: (id) => toggleBlock(set, get, id),
  removeChat: (id) => removeChat(set, get, id),
}));
