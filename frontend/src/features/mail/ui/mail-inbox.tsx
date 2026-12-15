"use client";

import { useEffect, useSyncExternalStore } from "react";

import { useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "use-intl";

import { useDirection } from "@/components/ui/direction";
import { Drawer, DrawerContent, DrawerDescription, DrawerTitle } from "@/components/ui/drawer";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { useSidebar } from "@/components/ui/sidebar";
import { setClientCookie } from "@/lib/cookie.client";

import {
  DEFAULT_MAIL_LAYOUT,
  MAIL_DETAIL_PANEL_ID,
  MAIL_LAYOUT_COOKIE,
  MAIL_LIST_PANEL_ID,
} from "../domain/mail-layout";
import { ensureMailbox } from "../model/mail-commands";
import { mailRoute, useOpenId } from "../model/mail-route";
import { mailKeys, useMailbox } from "../model/queries";
import { useDraftSync } from "../model/use-draft-sync";
import { useMailLive } from "../model/use-mail-live";
import { ComposerWindow } from "./composer/composer-window";
import { ListPane } from "./list/list-pane";
import { MailboxNotice } from "./mailbox-notice";
import { ReaderPane } from "./reader/reader-pane";

const subscribeToNothing = () => () => undefined;
const onClient = (): boolean => true;
const onServer = (): boolean => false;

/** Почта: список и письмо рядом на компьютере, письмо в шторке на телефоне; новые письма приходят сами. */
export function MailInbox({ defaultLayout }: { defaultLayout: readonly number[] | undefined }) {
  const mailbox = useMailbox();
  const client = useQueryClient();
  const ready = mailbox.data?.status === "ready";
  useMailLive(ready);
  useDraftSync();

  // Ящик аккаунта, созданного до почты, создаётся при первом открытии; ошибку показывает плашка.
  useEffect(() => {
    if (!mailbox.isError) return;
    void ensureMailbox().then(() => client.invalidateQueries({ queryKey: mailKeys.all() }));
  }, [client, mailbox.isError]);

  const isClient = useSyncExternalStore(subscribeToNothing, onClient, onServer);
  const { isMobile } = useSidebar();
  if (!isClient) return null;

  return (
    <div className="flex h-dvh min-h-0 flex-col overflow-hidden">
      <MailboxNotice mailbox={mailbox.data} />
      <div className="min-h-0 flex-1">{isMobile ? <MobileMail /> : <DesktopMail defaultLayout={defaultLayout} />}</div>
      <ComposerWindow />
    </div>
  );
}

function MobileMail() {
  const t = useTranslations("mail.reader");
  const openId = useOpenId();
  return (
    <>
      <ListPane />
      <Drawer open={openId !== null} onOpenChange={(open) => (open ? undefined : mailRoute.open(null))}>
        <DrawerContent className="h-[92dvh]">
          <DrawerTitle className="sr-only">{t("drawerTitle")}</DrawerTitle>
          <DrawerDescription className="sr-only">{t("drawerDescription")}</DrawerDescription>
          <ReaderPane />
        </DrawerContent>
      </Drawer>
    </>
  );
}

function DesktopMail({ defaultLayout }: { defaultLayout: readonly number[] | undefined }) {
  const direction = useDirection();
  const layout = defaultLayout ?? DEFAULT_MAIL_LAYOUT;
  const list = (
    <ResizablePanel key="list" id={MAIL_LIST_PANEL_ID} defaultSize={`${layout[0]}%`} minSize="28%" className="min-h-0">
      <ListPane />
    </ResizablePanel>
  );
  const detail = (
    <ResizablePanel
      key="detail"
      id={MAIL_DETAIL_PANEL_ID}
      defaultSize={`${layout[1]}%`}
      minSize="34%"
      className="min-h-0"
    >
      <ReaderPane />
    </ResizablePanel>
  );
  const handle = <ResizableHandle key="handle" withHandle />;
  return (
    // Библиотека панелей меряет слева направо: в RTL панели меняются местами, а группа остаётся LTR.
    <ResizablePanelGroup
      key={direction}
      dir="ltr"
      orientation="horizontal"
      className="h-full"
      onLayoutChanged={(sizes) =>
        setClientCookie(MAIL_LAYOUT_COOKIE, JSON.stringify([sizes[MAIL_LIST_PANEL_ID], sizes[MAIL_DETAIL_PANEL_ID]]))
      }
    >
      {direction === "rtl" ? [detail, handle, list] : [list, handle, detail]}
    </ResizablePanelGroup>
  );
}
