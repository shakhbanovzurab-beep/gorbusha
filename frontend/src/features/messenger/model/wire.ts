import type { components } from "@/lib/api/generated/schema";

import type { CreateMessageBody } from "../api/messaging-api";

import type { Chat, Message, MessageContent } from "../domain/types";

export type ConversationRow = components["schemas"]["ConversationOut"];
export type MessageRow = components["schemas"]["ConversationMessageOut"];

/** One message as the socket publishes it; the sender tells which side it is. */
export interface SocketMessage {
  id: string;
  client_id: string;
  seq: number;
  sender: { account_id: string; user_id: string; name: string };
  at: string;
  kind: string;
  body: Record<string, unknown>;
  read: boolean;
  reply_to: string | null;
  forwarded_from: string | null;
  edited_at: string | null;
  reactions: Record<string, number>;
  my_reaction: string | null;
  attachments: {
    id: string;
    name: string;
    content_type: string;
    size_bytes: number;
    image: boolean;
    url: string | null;
  }[];
}

export interface SendOptions {
  replyTo?: string;
  forwardedFrom?: string;
}

const text = (value: unknown) => (typeof value === "string" ? value : "");
const number = (value: unknown, fallback = 0) =>
  typeof value === "number" && Number.isFinite(value) ? value : fallback;

/** The body of a stored message as the bubble component understands it. */
export function contentOf(row: {
  kind: string;
  body: Record<string, unknown>;
  attachments?: SocketMessage["attachments"];
}): MessageContent {
  const attachment = row.attachments?.[0];
  const url = attachment?.url ?? "";
  const name = attachment?.name ?? "Файл";
  switch (row.kind) {
    case "location":
      return {
        kind: "location",
        lat: number(row.body.lat),
        lon: number(row.body.lon),
        accuracy: row.body.accuracy === undefined ? undefined : number(row.body.accuracy),
      };
    case "image":
      return { kind: "image", url, name };
    case "video":
      return { kind: "video", url, name };
    case "document":
      return { kind: "document", url, name, size: attachment?.size_bytes ?? 0 };
    case "audio":
      return { kind: "audio", url, duration: number(row.body.duration) };
    case "video_note":
      return { kind: "videoNote", url, duration: number(row.body.duration) };
    default:
      return { kind: "text", text: text(row.body.text) };
  }
}

function messageFrom(
  row: {
    id: string;
    client_id: string;
    seq: number;
    at: string;
    kind: string;
    body: Record<string, unknown>;
    read: boolean;
    reply_to: string | null;
    forwarded_from: string | null;
    edited_at: string | null;
    reactions: Record<string, number>;
    my_reaction: string | null;
    attachments?: SocketMessage["attachments"];
  },
  from: "me" | "them",
): Message {
  return {
    ...contentOf(row),
    id: row.id,
    clientId: row.client_id,
    seq: row.seq,
    from,
    at: Date.parse(row.at),
    read: row.read,
    replyTo: row.reply_to ?? undefined,
    forwardedFrom: row.forwarded_from ?? undefined,
    editedAt: row.edited_at ? Date.parse(row.edited_at) : undefined,
    reactions: row.reactions ?? {},
    myReaction: row.my_reaction ?? undefined,
  };
}

/** A history row, which already knows which side sent it. */
export function messageOf(row: MessageRow): Message {
  return messageFrom(row, row.from_me ? "me" : "them");
}

/** A socket message; the sender's account is compared with the connected one. */
export function socketMessageOf(row: SocketMessage, accountId: string | null): Message {
  return messageFrom(row, row.sender.account_id === accountId ? "me" : "them");
}

/** The one-line preview before the history itself is loaded. */
export function previewOf(row: NonNullable<ConversationRow["last_message"]>): Message {
  const base = {
    id: `last-${row.seq}`,
    seq: row.seq,
    from: (row.from_me ? "me" : "them") as "me" | "them",
    at: Date.parse(row.at),
    read: true,
  };
  if (row.kind === "location") return { ...base, kind: "location", lat: 0, lon: 0 };
  if (row.kind === "image") return { ...base, kind: "image", url: "", name: row.text };
  if (row.kind === "video") return { ...base, kind: "video", url: "", name: row.text };
  if (row.kind === "document") return { ...base, kind: "document", url: "", name: row.text || "Документ", size: 0 };
  if (row.kind === "audio") return { ...base, kind: "audio", url: "", duration: 0 };
  if (row.kind === "video_note") return { ...base, kind: "videoNote", url: "", duration: 0 };
  return { ...base, kind: "text", text: row.text };
}

/** A conversation as the list and the pane use it. */
export function conversationOf(row: ConversationRow): Chat {
  return {
    id: row.id,
    accountId: row.counterpart.account_id,
    name: row.counterpart.name,
    phone: row.counterpart.phone,
    online: row.counterpart.online,
    unread: row.counterpart.unread,
    pinned: row.counterpart.pinned,
    blocked: row.counterpart.blocked,
    pinnedMessageId: row.pinned_message_id,
    messages: [],
    lastMessage: row.last_message ? previewOf(row.last_message) : undefined,
  };
}

/** The optimistic copy shown before the server answers. */
export function optimisticMessage(content: MessageContent, id: string, clientId: string, at: number): Message {
  return { ...content, id, clientId, from: "me", at, read: false };
}

/** The API request of a send; null when a file has not finished uploading. */
export function requestOf(
  content: MessageContent,
  clientId: string,
  options: SendOptions = {},
): CreateMessageBody | null {
  const common = {
    client_id: clientId,
    reply_to: options.replyTo ?? null,
    forwarded_from: options.forwardedFrom ?? null,
  };
  if (content.kind === "text") return { ...common, kind: "text", body: { text: content.text } };
  if (content.kind === "location") {
    return {
      ...common,
      kind: "location",
      body: { lat: content.lat, lon: content.lon, accuracy: content.accuracy },
    };
  }
  if (!content.uploadId) return null;
  const attachment = { upload_id: content.uploadId };
  if (content.kind === "audio") {
    return { ...common, kind: "audio", body: { duration: content.duration }, attachments: [attachment] };
  }
  if (content.kind === "videoNote") {
    return {
      ...common,
      kind: "video_note",
      body: { duration: content.duration },
      attachments: [attachment],
    };
  }
  if (content.kind === "image") {
    return { ...common, kind: "image", body: {}, attachments: [attachment] };
  }
  if (content.kind === "video") {
    return { ...common, kind: "video", body: {}, attachments: [attachment] };
  }
  return { ...common, kind: "document", body: {}, attachments: [attachment] };
}
