import type { ComplaintDetail } from "../domain/complaint";
import { moment } from "./complaint-format";
import { ComplaintStatusBadge } from "./status-badge";

/** The right-hand summary of a complaint: status, dates, decision and reporter contact. */
export function ComplaintDetailAside({ detail }: { detail: ComplaintDetail }) {
  const item = detail.complaint;
  return (
    <aside className="flex flex-col gap-3 rounded-lg border p-4 text-sm">
      <h3 className="font-medium">Состояние</h3>
      <div>
        <p className="text-muted-foreground text-xs">Статус</p>
        <ComplaintStatusBadge status={item.status} />
      </div>
      <div>
        <p className="text-muted-foreground text-xs">Обновлена</p>
        <p>{moment(item.updated_at)}</p>
      </div>
      <div>
        <p className="text-muted-foreground text-xs">Решение</p>
        <p className="whitespace-pre-wrap break-words" dir="auto">
          {item.resolution || "Ещё не принято"}
        </p>
      </div>
      <div>
        <p className="text-muted-foreground text-xs">Почта заявителя</p>
        <p className="break-all">{item.reporter_email || "—"}</p>
      </div>
    </aside>
  );
}
