export type MessageFrom = "me" | "them";

/** What a message carries; every kind is sent and rendered by the messenger. */
export type MessageContent =
  | { kind: "text"; text: string }
  | { kind: "image"; url: string; name: string; caption?: string; uploadId?: string; pending?: File }
  | { kind: "video"; url: string; name: string; caption?: string; uploadId?: string; pending?: File }
  | { kind: "document"; url: string; name: string; size: number; caption?: string; uploadId?: string; pending?: File }
  // `pending` — the bytes of a file or a recording that is already on screen and still
  // uploading: the bubble shows at once, the upload goes on in the background.
  | {
      kind: "audio";
      url: string;
      duration: number;
      uploadId?: string;
      pending?: File;
      waveform?: number[];
      transcript?: string;
    }
  | { kind: "videoNote"; url: string; duration: number; uploadId?: string; pending?: File; transcript?: string }
  | { kind: "location"; lat: number; lon: number; accuracy?: number }
  | { kind: "call"; media: "audio" | "video"; status: "ended" | "missed" | "declined"; duration: number };

export type Message = MessageContent & {
  id: string;
  clientId?: string;
  seq?: number;
  from: MessageFrom;
  at: number;
  /** Ревизия беседы, в которой сообщение таким стало: более старая копия его не затирает. */
  revision?: number;
  /** The recording is on screen and its bytes are still uploading: 0..1. */
  uploading?: boolean;
  uploadProgress?: number;
  /** The send did not go through; the bubble stays with «retry» and «delete». */
  failed?: boolean;
  /** The stored file of a media message, for a fresh link when the signed one has lapsed. */
  attachmentId?: string;
  replyTo?: string;
  forwardedFrom?: string;
  editedAt?: number;
  reactions?: Record<string, number>;
  myReaction?: string;
};

/** One conversation with a shop. */
export interface Chat {
  id: string;
  /** The counterpart account of a direct conversation. */
  accountId: string;
  name: string;
  phone: string;
  avatarUrl?: string | null;
  online: boolean;
  unread: number;
  pinned: boolean;
  blocked: boolean;
  /** Закреплённые сообщения по порядку. */
  pinnedMessageIds: string[];
  /** Their loaded copies, so the strip can show them before the history reaches them. */
  pinnedMessages: Message[];
  /** Непрерывный кусок истории до самого нового сообщения; неотправленные — всегда в конце. */
  messages: Message[];
  /** Последнее сообщение беседы: из списка, пока история не загружена, затем из неё. */
  lastMessage?: Message;
  /** Новейшая страница истории уже в `messages`. До этого там могут лежать только неотправленные. */
  loaded: boolean;
  /** Выше загруженного куска есть ещё сообщения. */
  hasOlder: boolean;
  /** До какой ревизии применены изменения и какую ревизию вкладка уже видела у сервера. */
  revision: number;
  latestRevision: number;
  /** Докуда прочитал этот аккаунт и докуда получил и прочитал собеседник. */
  readSeq: number;
  peerReadSeq: number;
  peerDeliveredSeq: number;
  /** Черта «Новые сообщения» стоит после этого номера; null — черты нет. */
  dividerSeq: number | null;
}

/** A photo or a video opened in the full-screen viewer. */
/** Что открывают из переписки поверх неё: фото, видео или место на карте. */
export type OpenedItem = MediaItem | Extract<MessageContent, { kind: "location" }>;

export interface MediaItem {
  kind: "image" | "video";
  url: string;
  name: string;
}
