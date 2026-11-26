"use client";

import { useFormatter, useTranslations } from "use-intl";

import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { ResourceState } from "@/lib/polling-resource";

import type { MailInsightsResponse } from "../domain/leo-insights";
import type { InboxBrief, LeoMailView } from "../domain/leo-triage";
import type { Mail, MailFolderView } from "../domain/mail";
import { LeoFocusList } from "./leo-focus-list";
import { LeoInboxStatus } from "./leo-inbox-status";
import { MailList } from "./mail-list";

/** Содержимое вкладок: очередь Leo или все письма папки. */
export function InboxBody({
  isInbox,
  folder,
  state,
  views,
  brief,
  visible,
  pinnedMails,
  unpinnedMails,
  onSelectMail,
  onShowAll,
}: {
  isInbox: boolean;
  folder: MailFolderView;
  state: ResourceState<MailInsightsResponse>;
  views: ReadonlyMap<string, LeoMailView>;
  brief: InboxBrief;
  visible: Mail[];
  pinnedMails: Mail[];
  unpinnedMails: Mail[];
  onSelectMail?: (mail: Mail) => void;
  onShowAll: () => void;
}) {
  const t = useTranslations("mail");
  const format = useFormatter();

  if (!isInbox) {
    return (
      <TabsContent value="all" className="flex min-h-0 flex-col gap-1.5">
        {visible.length === 0 ? (
          <p className="px-3 py-10 text-center text-muted-foreground text-sm">{t("inbox.empty")}</p>
        ) : (
          <MailList
            groups={[{ id: folder, title: t(`nav.${folder}`), items: visible }]}
            views={views}
            inboxView="all"
            onSelectMail={onSelectMail}
          />
        )}
      </TabsContent>
    );
  }

  return (
    <>
      <div className="flex flex-col gap-3 px-2">
        <Separator />
        <TabsList className="w-full">
          <TabsTrigger value="focus">
            {t("inbox.needsYou")}
            {state.status === "ready" ? (
              <Badge variant="secondary" className="tabular-nums">
                {format.number(brief.waiting.length)}
              </Badge>
            ) : null}
          </TabsTrigger>
          <TabsTrigger value="all">
            {t("inbox.allMail")}
            <Badge variant="secondary" className="tabular-nums">
              {format.number(visible.length)}
            </Badge>
          </TabsTrigger>
        </TabsList>
      </div>

      <TabsContent value="focus" className="flex min-h-0 flex-col gap-1.5">
        <LeoFocusList state={state} views={views} brief={brief} onSelectMail={onSelectMail} onShowAll={onShowAll} />
      </TabsContent>
      <TabsContent value="all" className="flex min-h-0 flex-col gap-1.5">
        <div className="px-3">
          <LeoInboxStatus state={state} brief={brief} />
        </div>
        {visible.length === 0 ? (
          <p className="px-3 py-10 text-center text-muted-foreground text-sm">{t("inbox.empty")}</p>
        ) : (
          <MailList
            groups={[
              { id: "pinned", title: t("inbox.pinnedGroup", { count: pinnedMails.length }), items: pinnedMails },
              { id: "inbox", title: t("inbox.inboxGroup", { count: unpinnedMails.length }), items: unpinnedMails },
            ]}
            views={views}
            inboxView="all"
            onSelectMail={onSelectMail}
          />
        )}
      </TabsContent>
    </>
  );
}
