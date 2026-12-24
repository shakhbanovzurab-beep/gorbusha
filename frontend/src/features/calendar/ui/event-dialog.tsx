"use client";

import { Dialog, DialogContent } from "@/components/ui/dialog";

import type { CalendarCategory, CalendarEvent, EventDraft } from "../domain/calendar-event";
import type { EventEditor } from "../model/use-calendar-events";
import { EventDetails } from "./event-details";
import { EventForm } from "./event-form";

/** The one dialog that is either the full form or the event card. */
export function EventDialog({
  editor,
  detail,
  categories,
  onCreateCategory,
  onSave,
  onCancel,
  onEdit,
  onDelete,
}: {
  editor: EventEditor | null;
  detail: CalendarEvent | null;
  categories: CalendarCategory[];
  onCreateCategory: (name: string, color: string) => Promise<CalendarCategory>;
  onSave: (draft: EventDraft) => void;
  onCancel: () => void;
  onEdit: (event: CalendarEvent) => void;
  onDelete: (event: CalendarEvent) => void;
}) {
  return (
    <Dialog
      open={editor !== null || detail !== null}
      onOpenChange={(open) => {
        if (!open) onCancel();
      }}
    >
      <DialogContent className="min-w-0 overflow-x-hidden sm:max-w-2xl">
        {editor ? (
          <EventForm
            key={`${editor.event?.id ?? "new"}:${editor.draft.start.toISOString()}`}
            draft={editor.draft}
            categories={categories}
            onCreateCategory={onCreateCategory}
            onSave={onSave}
            onCancel={onCancel}
          />
        ) : detail ? (
          <EventDetails
            event={detail}
            onEdit={() => onEdit(detail)}
            onDelete={() => onDelete(detail)}
            onClose={onCancel}
          />
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
