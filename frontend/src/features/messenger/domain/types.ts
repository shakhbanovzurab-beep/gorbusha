export type MessageFrom = "me" | "them";

/** What a message carries; every kind is sent and rendered by the messenger. */
export type MessageContent =
  | { kind: "text"; text: string }
  | { kind: "image"; url: string; name: string }
  | { kind: "video"; url: string; name: string }
  | { kind: "document"; url: string; name: string; size: number }
  | { kind: "audio"; url: string; duration: number }
  | { kind: "videoNote"; url: string; duration: number }
  | { kind: "location"; lat: number; lon: number; accuracy?: number };

export type Message = MessageContent & {
  id: string;
  from: MessageFrom;
  at: number;
  /** Outgoing messages start unread (one check) and become read (two checks). */
  read?: boolean;
  replyTo?: string;
  forwardedFrom?: string;
  editedAt?: number;
  reactions?: Record<string, number>;
  myReaction?: string;
};

/** One conversation with a shop. */
export interface Chat {
  id: string;
  name: string;
  phone: string;
  online: boolean;
  unread: number;
  pinned: boolean;
  blocked: boolean;
  pinnedMessageId?: string | null;
  messages: Message[];
}

/** A photo or a video opened in the full-screen viewer. */
export interface MediaItem {
  kind: "image" | "video";
  url: string;
  name: string;
}
