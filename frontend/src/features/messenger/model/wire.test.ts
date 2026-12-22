import { describe, expect, it } from "vitest";

import { requestOf } from "./request";
import type { ConversationRow, MessageRow } from "./wire";
import { conversationOf, messageOf, optimisticMessage, socketMessageOf } from "./wire";

const conversation: ConversationRow = {
  id: "c-1",
  kind: "direct",
  counterpart: {
    account_id: "a-2",
    name: "Поставщик",
    phone: "+7 812",
    avatar_url: null,
    online: true,
    unread: 2,
    pinned: true,
    blocked: false,
  },
  last_message: {
    seq: 4,
    kind: "text",
    text: "Есть в наличии?",
    at: "2026-11-23T09:00:00Z",
    from_me: false,
  },
  pinned_message_id: "m-1",
  pinned_message_ids: ["m-1"],
  pinned: true,
  hidden: false,
  revision: 9,
  read_seq: 2,
  delivered_seq: 4,
  peer_read_seq: 1,
  peer_delivered_seq: 3,
};

const row: MessageRow = {
  id: "m-1",
  client_id: "client-1",
  seq: 1,
  from_me: true,
  sender: { account_id: "a-1", user_id: "u-1", name: "Анна" },
  at: "2026-11-23T09:00:00Z",
  kind: "image",
  body: { caption: "Новая партия" },
  read: false,
  delivered: true,
  revision: 7,
  reacted_by: { "u-1": "👍" },
  reply_to: null,
  forwarded_from: null,
  edited_at: null,
  reactions: { "👍": 1 },
  my_reaction: "👍",
  attachments: [
    {
      id: "f-1",
      name: "partia.png",
      content_type: "image/png",
      size_bytes: 120,
      image: true,
      url: "https://files.test/partia.png",
    },
  ],
};

describe("the messaging wire", () => {
  it("maps a conversation and its preview", () => {
    const chat = conversationOf(conversation);
    expect(chat.accountId).toBe("a-2");
    expect(chat.lastMessage).toMatchObject({ kind: "text", text: "Есть в наличии?", from: "them" });
    expect([chat.unread, chat.pinned, chat.pinnedMessageIds]).toEqual([2, true, ["m-1"]]);
    expect([chat.readSeq, chat.peerReadSeq, chat.peerDeliveredSeq, chat.latestRevision]).toEqual([2, 1, 3, 9]);
  });

  it("maps a stored file message and the socket's side", () => {
    const message = messageOf(row);
    expect(message).toMatchObject({
      kind: "image",
      url: "https://files.test/partia.png",
      name: "partia.png",
      clientId: "client-1",
      from: "me",
      reactions: { "👍": 1 },
      myReaction: "👍",
      caption: "Новая партия",
      revision: 7,
    });
    const socket = socketMessageOf(
      { ...row, sender: { ...row.sender, account_id: "a-2" } } as unknown as Parameters<typeof socketMessageOf>[0],
      { accountId: "a-1", userId: "u-2" },
    );
    expect([socket.from, socket.myReaction]).toEqual(["them", undefined]);
  });

  it("builds a request only after the file is uploaded", () => {
    expect(requestOf({ kind: "text", text: "Привет" }, "c-1")).toMatchObject({
      kind: "text",
      body: { text: "Привет" },
      client_id: "c-1",
    });
    expect(requestOf({ kind: "document", url: "blob:x", name: "a.pdf", size: 3 }, "c-1")).toBeNull();
    expect(
      requestOf({ kind: "document", url: "blob:x", name: "a.pdf", size: 3, uploadId: "u-1" }, "c-1", {
        forwardedFrom: "Техномир",
      }),
    ).toMatchObject({
      kind: "document",
      attachments: [{ upload_id: "u-1" }],
      forwarded_from: "Техномир",
    });
  });

  it("keeps the optimistic message on the sender's side", () => {
    const message = optimisticMessage({ kind: "text", text: "Привет" }, "temp", "temp", 10);
    expect([message.id, message.clientId, message.from, message.seq]).toEqual(["temp", "temp", "me", undefined]);
  });
});
