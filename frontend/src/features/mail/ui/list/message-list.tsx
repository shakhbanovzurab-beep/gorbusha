"use client";

import { useEffect, useRef } from "react";

import { useVirtualizer } from "@tanstack/react-virtual";
import { Inbox } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";

import { type DayGroup, dayGroupOf } from "../../domain/mail-dates";
import type { MailMessage } from "../../domain/types";
import type { useMessages } from "../../model/queries";
import { MessageRow } from "./message-row";

type Row = { kind: "group"; group: DayGroup } | { kind: "message"; message: MailMessage };

const ROW = 76;
const SKELETON_ROWS = ["a", "b", "c", "d", "e", "f", "g", "h"] as const;
const HEADER = 32;

function rowsOf(items: MailMessage[]): Row[] {
  const rows: Row[] = [];
  let last: DayGroup | null = null;
  for (const message of items) {
    const group = dayGroupOf(message.sent_at);
    if (group !== last) rows.push({ kind: "group", group });
    last = group;
    rows.push({ kind: "message", message });
  }
  return rows;
}

/** Письма страницами, отрисовываются только видимые строки; следующая страница — у конца прокрутки. */
export function MessageList({ query, items }: { query: ReturnType<typeof useMessages>; items: MailMessage[] }) {
  "use no memo";
  const t = useTranslations("mail.list");
  const scroller = useRef<HTMLDivElement>(null);
  const rows = rowsOf(items);
  // Библиотека держит изменяемый измеритель вне модели React Compiler — так она устроена.
  // react-doctor-disable-next-line react-hooks-js/incompatible-library
  const virtual = useVirtualizer({
    count: rows.length,
    getScrollElement: () => scroller.current,
    estimateSize: (index) => (rows[index]?.kind === "group" ? HEADER : ROW),
    overscan: 8,
  });
  const visible = virtual.getVirtualItems();
  const lastIndex = visible.at(-1)?.index ?? 0;
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = query;

  useEffect(() => {
    if (hasNextPage && !isFetchingNextPage && lastIndex >= rows.length - 10) void fetchNextPage();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage, lastIndex, rows.length]);

  if (query.isPending) return <ListSkeleton />;
  if (query.isError)
    return (
      <Empty className="h-full">
        <EmptyHeader>
          <EmptyTitle>{t("loadFailed")}</EmptyTitle>
        </EmptyHeader>
        <Button variant="outline" size="sm" onClick={() => void query.refetch()}>
          {t("retry")}
        </Button>
      </Empty>
    );
  if (items.length === 0)
    return (
      <Empty className="h-full">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <Inbox />
          </EmptyMedia>
          <EmptyTitle>{t("empty")}</EmptyTitle>
          <EmptyDescription>{t("emptyHint")}</EmptyDescription>
        </EmptyHeader>
      </Empty>
    );

  return (
    <div ref={scroller} className="h-full overflow-y-auto overscroll-contain">
      <ul className="relative w-full" style={{ height: virtual.getTotalSize() }} aria-label={t("label")}>
        {visible.map((item) => {
          const row = rows[item.index];
          if (!row) return null;
          return (
            <li
              key={item.key}
              data-index={item.index}
              ref={virtual.measureElement}
              className="absolute inset-x-0 top-0"
              style={{ transform: `translateY(${item.start}px)` }}
            >
              {row.kind === "group" ? (
                <div className="px-4 pt-3 pb-1 text-muted-foreground text-xs">{t(`groups.${row.group}`)}</div>
              ) : (
                <MessageRow message={row.message} />
              )}
            </li>
          );
        })}
      </ul>
      {isFetchingNextPage ? (
        <div className="flex justify-center py-3">
          <Spinner />
        </div>
      ) : null}
    </div>
  );
}

function ListSkeleton() {
  return (
    <div className="flex flex-col gap-1 p-3" aria-busy="true">
      {SKELETON_ROWS.map((row) => (
        <Skeleton key={row} className="h-16 w-full" />
      ))}
    </div>
  );
}
