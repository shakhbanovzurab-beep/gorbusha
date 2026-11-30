"use client";

import { Pencil, Trash2 } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";

import { type CalendarEvent, eventColor } from "../domain/calendar-event";
import { EventFacts } from "./event-facts";
import { EventLinkCard } from "./event-link-card";

/** The event card: what it is, what it points at, and what one may do with it. */
export function EventDetails({
  event,
  onEdit,
  onDelete,
  onClose,
}: {
  event: CalendarEvent;
  onEdit: () => void;
  onDelete: () => void;
  onClose: () => void;
}) {
  const t = useTranslations("calendar");
  const common = useTranslations("common");
  const color = eventColor(event);

  return (
    <div className="flex min-w-0 flex-col gap-4 overflow-x-hidden">
      <div className="h-1.5 rounded-full" style={{ backgroundColor: color }} aria-hidden="true" />
      <DialogHeader>
        <DialogTitle className="pe-6 text-lg break-words" dir="auto">
          {event.title}
        </DialogTitle>
      </DialogHeader>
      {event.description ? (
        <p className="whitespace-pre-wrap break-words text-muted-foreground text-sm" dir="auto">
          {event.description}
        </p>
      ) : null}
      <EventFacts event={event} />
      {event.link ? <EventLinkCard link={event.link} /> : null}
      <DialogFooter>
        <Button type="button" variant="destructive" onClick={onDelete}>
          <Trash2 />
          {common("actions.delete")}
        </Button>
        <Button type="button" variant="outline" onClick={onClose}>
          {common("actions.close")}
        </Button>
        <Button type="button" onClick={onEdit}>
          <Pencil />
          {t("details.edit")}
        </Button>
      </DialogFooter>
    </div>
  );
}
