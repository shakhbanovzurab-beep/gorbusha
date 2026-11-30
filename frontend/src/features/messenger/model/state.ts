import type { Chat, Message, MessageContent } from "../domain/types";

export type MessengerStatus = "idle" | "loading" | "ready" | "error";

export interface SendOptions {
  replyTo?: string;
  forwardedFrom?: string;
  /** The send did not go through: the composer keeps what could not be sent. */
  onFailed?: () => void;
}

export interface MessengerState {
  chats: Chat[];
  activeId: string;
  status: MessengerStatus;
  role: "store" | "supplier" | null;
  connected: boolean;
  accountId: string | null;
  init: () => void;
  ensureConversation: (requested: string) => void;
  select: (id: string) => void;
  send: (chatId: string, content: MessageContent, options?: SendOptions) => void;
  react: (chatId: string, messageId: string, emoji: string) => void;
  pinMessage: (chatId: string, messageId: string) => void;
  focusMessage: (chatId: string, message: Message) => Promise<void>;
  loadPinned: (chatId: string) => void;
  editMessage: (chatId: string, messageId: string, text: string) => void;
  deleteMessage: (chatId: string, messageId: string) => void;
  deleteMessages: (chatId: string, ids: string[]) => void;
  forwardMessages: (sourceChatId: string, ids: string[], targetChatId: string) => void;
  togglePin: (id: string) => void;
  toggleBlock: (id: string) => void;
  removeChat: (id: string) => void;
}

/** What a model action may change in the store. */
export type SetMessenger = (
  change: Partial<MessengerState> | ((state: MessengerState) => Partial<MessengerState>),
) => void;

export type GetMessenger = () => MessengerState;

export type ChatWithUnread = Chat;

export type StoredMessage = Message;
