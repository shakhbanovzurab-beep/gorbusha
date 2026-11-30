"use client";

import { useTranslations } from "use-intl";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";

import type { EventDraft, EventRecurrence } from "../domain/calendar-event";
import { CalendarLinkPicker, NewRoomNote } from "./calendar-link-picker";

const FREQUENCIES = ["daily", "weekly", "monthly", "yearly"] as const;
const FREQUENCY_LABEL = {
  daily: "form.daily",
  weekly: "form.weekly",
  monthly: "form.monthly",
  yearly: "form.yearly",
} as const;
const LINKS = ["meeting", "task", "order", "supplier", "store", "user", "note", "event"] as const;
const LINK_LABEL = {
  meeting: "form.link_meeting",
  task: "form.link_task",
  order: "form.link_order",
  supplier: "form.link_supplier",
  store: "form.link_store",
  user: "form.link_user",
  note: "form.link_note",
  event: "form.link_event",
} as const;

const dateValue = (date: Date) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
const endOfDay = (day: string) => new Date(`${day}T23:59:59`);

/** How the event repeats and what platform object it belongs to. */
export function EventFormRepeat({
  draft,
  patch,
}: {
  draft: EventDraft;
  patch: (change: Partial<EventDraft>) => void;
}) {
  const t = useTranslations("calendar");
  const recurrence = draft.recurrence;
  const setRecurrence = (change: Partial<EventRecurrence> | null) => {
    if (change === null) return patch({ recurrence: null });
    patch({
      recurrence: {
        frequency: recurrence?.frequency ?? "weekly",
        interval: recurrence?.interval ?? 1,
        until: recurrence?.until,
        count: recurrence?.count,
        ...change,
      },
    });
  };

  return (
    <>
      <div className="grid gap-3 sm:grid-cols-3">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="event-recurrence">{t("form.recurrence")}</Label>
          <NativeSelect
            id="event-recurrence"
            className="w-full"
            value={recurrence?.frequency ?? ""}
            onChange={(event) =>
              setRecurrence(
                event.target.value
                  ? { frequency: event.target.value as EventRecurrence["frequency"] }
                  : null,
              )
            }
          >
            <NativeSelectOption value="">{t("form.noRecurrence")}</NativeSelectOption>
            {FREQUENCIES.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(FREQUENCY_LABEL[value])}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        {recurrence ? (
          <>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="event-interval">{t("form.interval")}</Label>
              <Input
                id="event-interval"
                type="number"
                min={1}
                max={365}
                value={recurrence.interval}
                onChange={(event) =>
                  setRecurrence({ interval: Math.max(1, Number(event.target.value) || 1) })
                }
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="event-until">{t("form.repeatUntil")}</Label>
              <Input
                id="event-until"
                type="date"
                value={recurrence.until ? dateValue(recurrence.until) : ""}
                onChange={(event) =>
                  setRecurrence({
                    until: event.target.value ? endOfDay(event.target.value) : undefined,
                  })
                }
              />
            </div>
          </>
        ) : null}
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="event-linked-type">{t("form.link")}</Label>
          <NativeSelect
            id="event-linked-type"
            className="w-full"
            value={draft.linkedType ?? ""}
            onChange={(event) =>
              patch({
                linkedType: event.target.value || null,
                linkedId: null,
                linkTitle: null,
              })
            }
          >
            <NativeSelectOption value="">{t("form.noLink")}</NativeSelectOption>
            {LINKS.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(LINK_LABEL[value])}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        {draft.linkedType ? (
          <div className="flex flex-col gap-1.5">
            <Label>{t("form.linkObject")}</Label>
            {draft.linkedType === "room" ? (
              <NewRoomNote existing={Boolean(draft.linkedId)} />
            ) : (
              <CalendarLinkPicker
                type={draft.linkedType}
                value={draft.linkedId ?? null}
                title={draft.linkTitle ?? null}
                onSelect={(id, title) => patch({ linkedId: id, linkTitle: title })}
              />
            )}
          </div>
        ) : null}
      </div>
    </>
  );
}
