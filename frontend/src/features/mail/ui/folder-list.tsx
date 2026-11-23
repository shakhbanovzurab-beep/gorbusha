"use client";

import { cn } from "cn";
import { Archive, FileText, Inbox, Send, ShieldAlert, Trash2 } from "lucide-react";
import { useTranslations } from "use-intl";

import type { MailFolder } from "../domain/contract";

const ICONS = {
  inbox: Inbox,
  sent: Send,
  drafts: FileText,
  trash: Trash2,
  spam: ShieldAlert,
  archive: Archive,
  other: Inbox,
} as const;

const LABELS = {
  inbox: "nav.inbox",
  sent: "nav.sent",
  drafts: "nav.drafts",
  trash: "nav.trash",
  spam: "nav.helpFeedback",
  archive: "nav.archive",
  other: "nav.inbox",
} as const;

export function FolderList({
  folders,
  chosen,
  onChoose,
}: {
  folders: MailFolder[];
  chosen: string | null;
  onChoose: (id: string) => void;
}) {
  const t = useTranslations("mail");
  return (
    <nav className="flex flex-col gap-0.5" aria-label={t("sidebar.folders")}>
      {folders.map((folder) => {
        const Icon = ICONS[folder.role as keyof typeof ICONS] ?? Inbox;
        return (
          <button
            key={folder.id}
            type="button"
            onClick={() => onChoose(folder.id)}
            className={cn(
              "flex items-center gap-2 rounded-lg px-2.5 py-2 text-start text-sm transition-colors hover:bg-muted/60",
              chosen === folder.id && "bg-muted font-medium",
            )}
          >
            <Icon className="size-4 shrink-0" aria-hidden="true" />
            <span className="min-w-0 flex-1 truncate">
              {folder.role === "other" || folder.role === "spam"
                ? folder.name
                : t(LABELS[folder.role as keyof typeof LABELS])}
            </span>
            {folder.unread > 0 ? (
              <span className="rounded-full bg-primary px-1.5 text-primary-foreground text-xs tabular-nums">
                {folder.unread}
              </span>
            ) : null}
          </button>
        );
      })}
    </nav>
  );
}
