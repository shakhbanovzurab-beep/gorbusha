"use client";

import { useTranslations } from "use-intl";

import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";

import type { EventDraft } from "../domain/calendar-event";

/**
 * Видеовстреча у события: ссылку создаёт сохранение. У события, связанного с заказом, задачей или другой записью,
 * переключателя нет — связь у события одна, её меняют на вкладке «Детали».
 */
export function EventFormRoom({ draft, patch }: { draft: EventDraft; patch: (change: Partial<EventDraft>) => void }) {
  const t = useTranslations("calendar");
  const on = draft.linkedType === "room";
  if (draft.linkedType && !on) return null;
  return (
    <div className="flex items-center justify-between gap-3 rounded-lg border px-3 py-2">
      <div className="flex min-w-0 flex-col gap-0.5">
        <Label htmlFor="event-room">{t("form.link_room")}</Label>
        <p id="event-room-hint" className="text-muted-foreground text-xs">
          {t(draft.linkedId ? "form.roomExisting" : "form.roomOnSave")}
        </p>
      </div>
      <Switch
        id="event-room"
        aria-describedby="event-room-hint"
        checked={on}
        onCheckedChange={(checked) => patch({ linkedType: checked ? "room" : null, linkedId: null, linkTitle: null })}
      />
    </div>
  );
}
