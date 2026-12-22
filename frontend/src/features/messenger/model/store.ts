import { create } from "zustand";

import { initialize } from "./actions";
import { sendTyping } from "./connection";
import { saveDraft } from "./drafts";
import { forwardMessages } from "./forward";
import { loadOlder, loadPinned, openChat, reachMessage, reloadChat } from "./history";
import { refreshMediaLink } from "./media-links";
import { edit, pin, react, remove, removeChat, toggleBlock, togglePin } from "./message-actions";
import { markSeen } from "./reading";
import { loadMoreChats } from "./refresh";
import { discardSend, retrySend, sendContent } from "./send";
import type { MessengerState } from "./state";
import { transcribe } from "./transcripts";

/** The live messenger: the API list and history, the socket's updates and the send queue. */
export const useMessengerStore = create<MessengerState>((set, get) => ({
  chats: [],
  nextCursor: null,
  activeId: "",
  status: "idle",
  role: null,
  connected: false,
  accountId: null,
  userId: null,
  typingUntil: {},
  drafts: {},

  init: () => void initialize(set, get),
  loadMoreChats: () => void loadMoreChats(set, get).catch(() => undefined),
  open: (requested) => openChat(set, get, requested),
  reload: (chatId) => void reloadChat(set, get, chatId),
  send: (chatId, content, options) => sendContent(set, get, chatId, content, options),
  retry: (chatId, clientId) => retrySend(set, get, chatId, clientId),
  discard: (chatId, clientId) => discardSend(set, get, chatId, clientId),
  loadOlder: (chatId) => loadOlder(set, get, chatId),
  typing: (chatId) => sendTyping(chatId),
  setDraft: (chatId, text) => saveDraft(set, chatId, text),
  leave: () => set({ activeId: "" }),
  seen: () => markSeen(set, get),
  transcribe: (chatId, messageId) => transcribe(set, get, chatId, messageId),
  refreshMedia: (chatId, messageId) => refreshMediaLink(set, get, chatId, messageId),
  react: (chatId, messageId, emoji) => react(set, get, chatId, messageId, emoji),
  pinMessage: (chatId, messageId) => pin(set, chatId, messageId),
  reach: (chatId, messageId) => reachMessage(set, get, chatId, messageId),
  loadPinned: (chatId) => void loadPinned(set, chatId),
  editMessage: (chatId, messageId, text) => edit(set, get, chatId, messageId, text),
  deleteMessages: (chatId, ids, forEveryone) => remove(set, get, chatId, ids, forEveryone),
  forwardMessages: (sourceChatId, ids, targetChatId) => forwardMessages(set, get, sourceChatId, ids, targetChatId),
  togglePin: (id) => togglePin(set, get, id),
  toggleBlock: (id) => toggleBlock(set, get, id),
  removeChat: (id) => removeChat(set, get, id),
}));
