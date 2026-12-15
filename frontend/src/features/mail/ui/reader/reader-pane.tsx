"use client";

import { useEffect, useEffectEvent } from "react";

import { MailOpen } from "lucide-react";
import { useTranslations } from "use-intl";

import { Empty, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";

import { useOpenId } from "../../model/mail-route";
import { useThread } from "../../model/queries";
import { useMailActions } from "../../model/use-mail-actions";
import { LeoCard } from "../leo/leo-card";
import { MessageCard } from "./message-card";
import { ReaderToolbar } from "./reader-toolbar";
import { ReplyBar } from "./reply-bar";

/** Открытая цепочка: заголовок, Leo, письма от старых к новым, быстрый ответ. Открытие помечает прочитанным. */
export function ReaderPane() {
  const t = useTranslations("mail.reader");
  const openId = useOpenId();
  const thread = useThread(openId);
  const actions = useMailActions();
  const messages = thread.data ?? [];
  const last = messages.at(-1);
  const unseen = messages.filter((item) => !item.seen).map((item) => item.id);
  const unseenKey = unseen.join(",");

  // Помечаем один раз на набор непрочитанных писем, а не на каждую отрисовку.
  const markRead = useEffectEvent((ids: string[]) => void actions.read(ids, true));
  useEffect(() => {
    if (unseenKey) markRead(unseenKey.split(","));
  }, [unseenKey]);

  if (!openId)
    return (
      <Empty className="h-full">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <MailOpen />
          </EmptyMedia>
          <EmptyTitle>{t("noSelection")}</EmptyTitle>
        </EmptyHeader>
      </Empty>
    );
  if (thread.isPending || !last)
    return (
      <div className="flex flex-col gap-3 p-4" aria-busy="true">
        <Skeleton className="h-6 w-2/3" />
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );

  const incoming = messages.findLast((item) => item.folder_role !== "sent") ?? last;
  return (
    <div className="flex h-full min-h-0 flex-col">
      <ReaderToolbar message={last} />
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
        <div className="mx-auto flex max-w-4xl flex-col gap-3 px-4 py-4">
          <h1 dir="auto" className="text-balance font-semibold text-xl leading-tight">
            {last.subject || t("noSubject")}
          </h1>
          <LeoCard message={incoming} />
          <div className="flex flex-col gap-2">
            {messages.map((message, index) => (
              <MessageCard
                key={message.id}
                message={message}
                defaultOpen={index === messages.length - 1 || !message.seen}
              />
            ))}
          </div>
        </div>
      </div>
      <ReplyBar message={incoming} />
    </div>
  );
}
