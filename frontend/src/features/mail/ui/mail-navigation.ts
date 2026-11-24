import { Archive, File, Inbox, type LucideIcon, Send, ShieldAlert, Star, Trash2 } from "lucide-react";

import type { MailFolderView } from "../domain/mail";

/** A sidebar entry; its name is `nav.<id>` in the `mail` catalog. */
export type MailNavItem = {
  id: MailFolderView;
  /** Unread or total messages, shown as a badge. */
  count?: number;
  icon: LucideIcon;
};

type MailNavigation = {
  navMain: MailNavItem[];
  folders: MailNavItem[];
};

export const mailNavigation: MailNavigation = {
  navMain: [
    { id: "inbox", icon: Inbox },
    { id: "priority", icon: Star },
  ],
  folders: [
    { id: "drafts", icon: File },
    { id: "sent", icon: Send },
    { id: "spam", icon: ShieldAlert },
    { id: "archive", icon: Archive },
    { id: "trash", icon: Trash2 },
  ],
};
