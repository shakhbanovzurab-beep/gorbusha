import type { Chat, Message } from "../domain/types";

/** Беседа и сообщение для тестов модели. */
export const testChat = (change: Partial<Chat> = {}): Chat => ({
  id: "c",
  accountId: "a-2",
  name: "Поставщик",
  phone: "",
  online: false,
  unread: 0,
  pinned: false,
  blocked: false,
  pinnedMessageIds: [],
  pinnedMessages: [],
  messages: [],
  loaded: true,
  hasOlder: false,
  revision: 0,
  latestRevision: 0,
  readSeq: 0,
  peerReadSeq: 0,
  peerDeliveredSeq: 0,
  dividerSeq: null,
  ...change,
});

export const testMessage = (seq: number, change: Partial<Message> = {}): Message =>
  ({
    id: `m${seq}`,
    clientId: `client-${seq}`,
    seq,
    from: "them",
    at: seq * 1_000,
    kind: "text",
    text: `text ${seq}`,
    revision: seq,
    ...change,
  }) as Message;

/** Своё сообщение, которое сервер ещё не принял. */
export const testUnsent = (clientId: string, at = 10_000): Message => ({
  id: clientId,
  clientId,
  from: "me",
  at,
  kind: "text",
  text: clientId,
});
