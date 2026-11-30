"use client";

import { Link2 } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Link } from "@/lib/navigation";

import type { CalendarEvent } from "../domain/calendar-event";

type EventLink = NonNullable<CalendarEvent["link"]>;

const LINK_LABEL = {
  room: "form.link_room",
  meeting: "form.link_meeting",
  task: "form.link_task",
  order: "form.link_order",
  supplier: "form.link_supplier",
  store: "form.link_store",
  user: "form.link_user",
  note: "form.link_note",
  event: "form.link_event",
} as const;

/** The card pointing an event at a room, order, task or another record. */
export function EventLinkCard({ link }: { link: EventLink }) {
  const t = useTranslations("calendar");
  const common = useTranslations("common");

  return (
    <div className="flex items-center gap-2 rounded-lg border bg-muted/30 p-3">
      <Link2 className="size-4 shrink-0 text-muted-foreground" />
      <div className="min-w-0 flex-1">
        <p className="text-muted-foreground text-xs">{t("details.linked")}</p>
        <p className="truncate text-sm" dir="auto">
          {link.title || t(LINK_LABEL[link.type as keyof typeof LINK_LABEL] ?? "details.linked")}
        </p>
      </div>
      <Button asChild size="sm" variant="outline">
        {link.url.startsWith("http") ? (
          <a href={link.url} target="_blank" rel="noreferrer">
            {common("actions.open")}
          </a>
        ) : (
          <Link href={link.url}>{common("actions.open")}</Link>
        )}
      </Button>
    </div>
  );
}
