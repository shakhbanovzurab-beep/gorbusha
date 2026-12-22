"use client";

import { Activity, useEffect } from "react";

import { useQueryClient } from "@tanstack/react-query";

import { ensureMailbox } from "../model/mail-commands";
import { useOpenId, useSidePanel } from "../model/mail-route";
import { mailKeys, useMailbox } from "../model/queries";
import { useDraftSync } from "../model/use-draft-sync";
import { useMailLive } from "../model/use-mail-live";
import { ComposerWindow } from "./composer/composer-window";
import { ListPane } from "./list/list-pane";
import { MailboxNotice } from "./mailbox-notice";
import { CalendarPanel } from "./panels/calendar-panel";
import { ContactsPanel } from "./panels/contacts-panel";
import { ReaderPane } from "./reader/reader-pane";
import { TopBar } from "./top-bar";

/**
 * Почта одним экраном, как в Timeweb: список во всю ширину, открытое письмо — вместо списка, справа по кнопке —
 * календарь дня или контакты. Список при чтении письма скрыт, но не размонтирован: прокрутка и подгруженные
 * страницы остаются на месте. Новые письма приходят сами.
 */
export function MailInbox() {
  const mailbox = useMailbox();
  const client = useQueryClient();
  const openId = useOpenId();
  const panel = useSidePanel();
  const ready = mailbox.data?.status === "ready";
  useMailLive(ready);
  useDraftSync();

  // Ящик аккаунта, созданного до почты, создаётся при первом открытии; ошибку показывает плашка.
  useEffect(() => {
    if (!mailbox.isError) return;
    void ensureMailbox().then(() => client.invalidateQueries({ queryKey: mailKeys.all() }));
  }, [client, mailbox.isError]);

  return (
    <div className="flex h-dvh min-h-0 flex-col overflow-hidden p-safe">
      <MailboxNotice mailbox={mailbox.data} />
      <TopBar />
      <div className="flex min-h-0 flex-1">
        <div className="min-w-0 flex-1">
          <Activity mode={openId === null ? "visible" : "hidden"}>
            <ListPane />
          </Activity>
          {openId === null ? null : <ReaderPane />}
        </div>
        {panel === "calendar" ? <CalendarPanel /> : null}
        {panel === "contacts" ? <ContactsPanel /> : null}
      </div>
      <ComposerWindow />
    </div>
  );
}
