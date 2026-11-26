"use client";

import { useState } from "react";

import { Tabs } from "@/components/ui/tabs";

import { STORE_MAILBOX } from "../data/scope";
import { briefInbox, type InboxView } from "../domain/leo-triage";
import type { Mail } from "../domain/mail";
import { useSyncMailbox } from "../model/account-mail";
import { insightsResource, useLeoInbox } from "../model/leo-insights";
import { useMail } from "../model/use-mail";
import { InboxBody } from "./inbox-body";
import { InboxHeader } from "./inbox-header";

interface InboxPaneProps {
  mails: Mail[];
  onSelectMail?: (mail: Mail) => void;
}

/** Колонка входящих: действия в заголовке, затем очередь Leo «Нужно вам» или все письма. */
export function InboxPane({ mails, onSelectMail }: InboxPaneProps) {
  const [{ selected, folder }] = useMail();
  const [inboxView, setInboxView] = useState<InboxView>(STORE_MAILBOX ? "all" : "focus");
  const [unreadFilter, setUnreadFilter] = useState({ folder, unreadOnly: false });
  const unreadOnly = unreadFilter.folder === folder ? unreadFilter.unreadOnly : false;
  const sync = useSyncMailbox();
  const { state, views } = useLeoInbox();
  const isInbox = folder === "inbox";
  const folderMails = mails.filter((mail) =>
    folder === "priority" ? mail.folder === "inbox" && mail.isPriority : mail.folder === folder,
  );
  const visible = unreadOnly ? folderMails.filter((mail) => !mail.isRead) : folderMails;
  const pinnedMails = visible.filter((mail) => mail.isPinned);
  const unpinnedMails = visible.filter((mail) => !mail.isPinned);
  const selectedMail = visible.find((mail) => mail.id === selected);
  const brief = briefInbox(unreadOnly ? mails.filter((mail) => !mail.isRead) : mails, views);
  const isRefreshing = (state.status === "ready" && state.refreshing) || sync.isPending;
  const refresh = async () => {
    await sync.mutateAsync();
    await insightsResource.refresh();
  };

  return (
    <Tabs
      value={isInbox ? inboxView : "all"}
      onValueChange={(value) => setInboxView(value === "all" ? "all" : "focus")}
      className="flex h-full min-h-0 flex-col gap-3 pt-3"
    >
      <InboxHeader
        folder={folder}
        unreadOnly={unreadOnly}
        isRefreshing={isRefreshing}
        selectedMail={selectedMail}
        onToggleUnread={() => setUnreadFilter({ folder, unreadOnly: !unreadOnly })}
        onRefresh={() => void refresh()}
      />
      <InboxBody
        isInbox={isInbox}
        folder={folder}
        state={state}
        views={views}
        brief={brief}
        visible={visible}
        pinnedMails={pinnedMails}
        unpinnedMails={unpinnedMails}
        onSelectMail={onSelectMail}
        onShowAll={() => setInboxView("all")}
      />
    </Tabs>
  );
}
