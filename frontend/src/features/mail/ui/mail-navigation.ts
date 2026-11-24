import { Archive, File, Inbox, type LucideIcon, Send, ShieldAlert, Star, Trash2 } from "lucide-react";

/** A sidebar entry; its name is `nav.<id>` in the `mail` catalog. */
export type MailNavItem = {
  id: "inbox" | "priority" | "drafts" | "sent" | "spam" | "archive" | "trash";
  /** Unread or waiting messages, shown as a badge. */
  count?: number;
  icon: LucideIcon;
  isActive: boolean;
};

type MailNavigation = {
  navMain: MailNavItem[];
  folders: MailNavItem[];
};

export const mailNavigation: MailNavigation = {
  navMain: [
    { id: "inbox", icon: Inbox, isActive: true },
    { id: "priority", icon: Star, isActive: false },
  ],
  folders: [
    { id: "drafts", icon: File, isActive: false },
    { id: "sent", icon: Send, isActive: false },
    { id: "spam", icon: ShieldAlert, isActive: false },
    { id: "archive", icon: Archive, isActive: false },
    { id: "trash", icon: Trash2, isActive: false },
  ],
};
