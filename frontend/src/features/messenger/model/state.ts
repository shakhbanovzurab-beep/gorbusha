import type { Chat, Message, MessageContent } from "../domain/types";

export type MessengerStatus = "idle" | "loading" | "ready" | "error";

export interface SendOptions {
  replyTo?: string;
  forwardedFrom?: string;
}

export interface MessengerState {
  chats: Chat[];
  /** Курсор следующей страницы списка бесед; null — загружены все. */
  nextCursor: string | null;
  activeId: string;
  status: MessengerStatus;
  role: "store" | "supplier" | null;
  connected: boolean;
  accountId: string | null;
  userId: string | null;
  /** Until when the other side shows as typing, by chat; a stale entry is ignored. */
  typingUntil: Record<string, number>;
  /** Недописанный текст по беседам. */
  drafts: Record<string, string>;
  init: () => void;
  loadMoreChats: () => void;
  /** Открыть беседу из адреса; ответ — её id, null — такой беседы нет. */
  open: (requested: string) => Promise<string | null>;
  /** Перечитать историю, которая не загрузилась. */
  reload: (chatId: string) => void;
  send: (chatId: string, content: MessageContent, options?: SendOptions) => void;
  /** Send a failed message again with the same client id, so a late success is not doubled. */
  retry: (chatId: string, clientId: string) => void;
  /** Отменить отправку: неотправленного сообщения больше нет. */
  discard: (chatId: string, clientId: string) => void;
  /** Read the page of older messages above the loaded ones. */
  loadOlder: (chatId: string) => Promise<void>;
  typing: (chatId: string) => void;
  setDraft: (chatId: string, text: string) => void;
  /** The person left the open chat (the list is on screen): new messages there stay unread. */
  leave: () => void;
  /** The open chat is on screen again: read it up to its newest message. */
  seen: () => void;
  /** The text of a voice message or a video note in a chat. */
  transcribe: (chatId: string, messageId: string) => Promise<string>;
  /** A fresh link for a media message whose signed link failed; null when there is none. */
  refreshMedia: (chatId: string, messageId: string) => Promise<string | null>;
  react: (chatId: string, messageId: string, emoji: string) => void;
  pinMessage: (chatId: string, messageId: string) => void;
  /** Загрузить историю до этого сообщения; false — его в беседе нет. */
  reach: (chatId: string, messageId: string) => Promise<boolean>;
  loadPinned: (chatId: string) => void;
  editMessage: (chatId: string, messageId: string, text: string) => void;
  /** `forEveryone` — своё удалить и у собеседника; чужое всегда удаляется только у себя. */
  deleteMessages: (chatId: string, ids: string[], forEveryone: boolean) => void;
  /** Сколько сообщений из выбранных удалось поставить на отправку. */
  forwardMessages: (sourceChatId: string, ids: string[], targetChatId: string) => number;
  togglePin: (id: string) => void;
  toggleBlock: (id: string) => void;
  removeChat: (id: string) => void;
}

/** What a model action may change in the store. */
export type SetMessenger = (
  change: Partial<MessengerState> | ((state: MessengerState) => Partial<MessengerState>),
) => void;

export type GetMessenger = () => MessengerState;

export const chatOf = (get: GetMessenger, chatId: string): Chat | undefined =>
  get().chats.find((chat) => chat.id === chatId);

export const messageIn = (chat: Chat | undefined, messageId: string): Message | undefined =>
  chat?.messages.find((item) => item.id === messageId);
