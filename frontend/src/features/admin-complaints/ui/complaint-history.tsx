import type { ComplaintDetail } from "../domain/complaint";
import { EVENT_KINDS, statusLabel } from "../domain/labels";
import { moment } from "./complaint-format";

/** The processing timeline of a complaint: status changes, replies and internal notes. */
export function ComplaintHistory({ events }: { events: ComplaintDetail["events"] }) {
  return (
    <section className="flex flex-col gap-2">
      <h3 className="font-medium text-sm">История обработки</h3>
      {events.length === 0 ? (
        <p className="text-muted-foreground text-sm">Действий пока нет.</p>
      ) : (
        <ol className="flex flex-col gap-2 border-s ps-4">
          {events.map((event) => (
            <li key={event.id} className="relative text-sm">
              <span className="absolute -start-[1.35rem] top-1.5 size-2 rounded-full bg-border ring-2 ring-background" />
              <p className="font-medium">
                {EVENT_KINDS[event.kind] ?? event.kind} · {moment(event.created_at)}
              </p>
              <p className="text-muted-foreground text-xs">
                {event.actor_name}
                {event.internal ? " · только для админов" : ""}
              </p>
              {event.kind === "status" ? (
                <p className="text-muted-foreground text-xs">Новый статус: {statusLabel(event.body)}</p>
              ) : event.body ? (
                <p className="mt-0.5 whitespace-pre-wrap break-words" dir="auto">
                  {event.body}
                </p>
              ) : null}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
