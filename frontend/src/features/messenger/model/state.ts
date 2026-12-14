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
  /** Until when the other side shows as typing, by chat; a stale entry is ignored. */
  typingUntil: Record<string, number>;
  init: () => void;
  ensureConversation: (requested: string) => void;
  select: (id: string) => void;
  send: (chatId: string, content: MessageContent, options?: SendOptions) => void;
  /** Send a failed message again with the same client id, so a late success is not doubled. */
  retry: (chatId: string, clientId: string) => void;
  /** Drop a failed message the person no longer wants to send. */
  discard: (chatId: string, clientId: string) => void;
  /** Read older messages above the loaded ones; false when the beginning is reached. */
  loadOlder: (chatId: string) => Promise<boolean>;
  typing: (chatId: string) => void;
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
