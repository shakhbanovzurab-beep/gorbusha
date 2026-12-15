"use client";

import { Sparkles } from "lucide-react";
import { useTranslations } from "use-intl";

import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";

import { useWaiting } from "../../model/queries";
import { WaitingCard } from "./waiting-card";

/** «Ждут вас»: письма, где Leo видит ожидаемое от человека действие, и его собственные обещания — срочное сверху. */
export function WaitingList() {
  const t = useTranslations("mail.waiting");
  const waiting = useWaiting();
  const items = waiting.data ?? [];
  const incoming = items.filter((item) => !item.outgoing);
  const promises = items.filter((item) => item.outgoing);

  if (waiting.isPending)
    return (
      <div className="flex flex-col gap-2 p-3" aria-busy="true">
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-28 w-full" />
      </div>
    );
  if (items.length === 0)
    return (
      <Empty className="h-full">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <Sparkles className="text-primary" />
          </EmptyMedia>
          <EmptyTitle>{t("emptyTitle")}</EmptyTitle>
          <EmptyDescription>{t("emptyHint")}</EmptyDescription>
        </EmptyHeader>
      </Empty>
    );

  return (
    <div className="h-full overflow-y-auto overscroll-contain bg-linear-to-b from-primary/5 to-transparent">
      <div className="flex flex-col gap-4 p-3">
        <p className="flex items-center gap-2 text-muted-foreground text-sm">
          <Sparkles className="size-4 text-primary" aria-hidden />
          {t("intro", { count: incoming.length })}
        </p>
        <section className="flex flex-col gap-2" aria-label={t("reply")}>
          {incoming.map((item) => (
            <WaitingCard key={item.message.id} item={item} />
          ))}
        </section>
        {promises.length > 0 ? (
          <section className="flex flex-col gap-2" aria-label={t("promises")}>
            <h2 className="font-medium text-sm">{t("promises")}</h2>
            {promises.map((item) => (
              <WaitingCard key={item.message.id} item={item} />
            ))}
          </section>
        ) : null}
      </div>
    </div>
  );
}
