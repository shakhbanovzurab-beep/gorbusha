"use client";

import type { ReactNode } from "react";

import { Link2, NotebookPen, Text, Video } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { ContextMenuTrigger } from "@/components/context-menu-trigger";
import { ContextMenu, ContextMenuContent } from "@/components/ui/context-menu";
import { ContextMenuItem, ContextMenuSeparator, ContextMenuShortcut } from "@/components/ui/context-menu-items";
import { noteDetailHref } from "@/features/notes/domain/notes-href";
import { useNotesBase } from "@/features/notes/model/notes-base";
import { copyText } from "@/lib/copy-text";
import { usePathname, useRouter } from "@/lib/navigation";

import type { Meeting } from "../domain/meeting";
import { roomHrefOf } from "../model/start-meeting";

type MeetingContextMenuProps = { meeting: Meeting; children: ReactNode };

/** Right-click actions of a meeting card: join, open its notes, copy the link or the title. */
export function MeetingContextMenu({ meeting, children }: MeetingContextMenuProps) {
  const t = useTranslations("meetings");
  const tc = useTranslations("common");
  const router = useRouter();
  const store = usePathname().startsWith("/store");
  const notes = useNotesBase();
  const noteId = meeting.recap?.noteId ?? meeting.recording?.noteId;
  const title = meeting.title.trim();

  const join = () => {
    if (!meeting.joinUrl) return;
    const href = roomHrefOf(meeting.joinUrl, store);
    if (href.startsWith("/app/meet/") || href.startsWith("/store/meet/")) router.push(href);
    else window.open(href, "_blank", "noopener,noreferrer");
  };

  const copyLink = async () => {
    if (!meeting.joinUrl) return;
    try {
      await copyText(new URL(meeting.joinUrl, window.location.origin).toString());
      toast.success(tc("feedback.linkCopied"));
    } catch {
      toast.error(tc("feedback.linkCopyFailed"));
    }
  };

  const copyTitle = async () => {
    try {
      await copyText(title);
      toast.success(t("menu.titleCopied"));
    } catch {
      toast.error(tc("feedback.linkCopyFailed"));
    }
  };

  if (!meeting.joinUrl && !noteId && !title) return children;

  return (
    <ContextMenu>
      <ContextMenuTrigger asChild>{children}</ContextMenuTrigger>
      <ContextMenuContent className="w-56">
        {meeting.joinUrl ? (
          <ContextMenuItem onSelect={join}>
            <Video />
            {t("join")}
            <ContextMenuShortcut>↵</ContextMenuShortcut>
          </ContextMenuItem>
        ) : null}
        {noteId ? (
          <ContextMenuItem onSelect={() => router.push(noteDetailHref(noteId, notes))}>
            <NotebookPen />
            {t("menu.openNotes")}
          </ContextMenuItem>
        ) : null}
        {meeting.joinUrl || noteId ? <ContextMenuSeparator /> : null}
        {meeting.joinUrl ? (
          <ContextMenuItem onSelect={() => void copyLink()}>
            <Link2 />
            {tc("actions.copyLink")}
          </ContextMenuItem>
        ) : null}
        {title ? (
          <ContextMenuItem onSelect={() => void copyTitle()}>
            <Text />
            {t("menu.copyTitle")}
          </ContextMenuItem>
        ) : null}
      </ContextMenuContent>
    </ContextMenu>
  );
}
