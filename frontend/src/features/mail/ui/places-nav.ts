import type { ComponentType } from "react";

import { Archive, File, Inbox, Mail, Paperclip, Send, ShieldAlert, Star, Trash2 } from "lucide-react";

import { LeoOrb } from "@/components/brand/leo-orb";

import type { MailCounts, MailPlace } from "../domain/types";

/** Пункт основного меню: его вид, значок и счётчик. Название — `nav.<id>` каталога `mail`. */
export type PlaceItem = {
  id: "inbox" | "waiting" | "important" | "unread" | "sent" | "drafts" | "archive" | "attachments" | "spam" | "trash";
  place: MailPlace;
  icon: ComponentType<{ className?: string }>;
  count?: (counts: MailCounts, inboxUnread: number) => number;
};

export const PLACES: readonly PlaceItem[] = [
  { id: "inbox", place: { kind: "view", view: "inbox" }, icon: Inbox, count: (_, unread) => unread },
  { id: "waiting", place: { kind: "waiting" }, icon: LeoOrb, count: (counts) => counts.waiting },
  { id: "important", place: { kind: "view", view: "important" }, icon: Star, count: (c) => c.important_unread },
  { id: "unread", place: { kind: "view", view: "unread" }, icon: Mail, count: (counts) => counts.unread },
  { id: "sent", place: { kind: "view", view: "sent" }, icon: Send },
  { id: "drafts", place: { kind: "drafts" }, icon: File, count: (counts) => counts.drafts },
  { id: "archive", place: { kind: "view", view: "archive" }, icon: Archive },
  { id: "attachments", place: { kind: "view", view: "attachments" }, icon: Paperclip },
  { id: "spam", place: { kind: "view", view: "spam" }, icon: ShieldAlert },
  { id: "trash", place: { kind: "view", view: "trash" }, icon: Trash2 },
];
