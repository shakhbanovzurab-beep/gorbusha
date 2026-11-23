import { CheckCircle2, Clock } from "lucide-react";

import type { AutomationRun } from "../model/automation-api";
import { shortDate } from "./format";

const ACTION_LABELS: Record<string, string> = {
  recalculate: "Полный пересчёт цен и наценок",
};

/** The latest manual runs of the account. */
export function AutomationHistory({ runs }: { runs: AutomationRun[] }) {
  return (
    <section className="flex flex-col rounded-xl border bg-card">
      <div className="flex items-center justify-between gap-3 border-b px-4 py-3">
        <h3 className="font-medium text-sm">История запусков</h3>
        <span className="text-muted-foreground text-xs">Последние 20</span>
      </div>
      <ul className="divide-y">
        {runs.map((run) => (
          <li key={run.id} className="flex items-center gap-3 px-4 py-3 text-sm">
            {run.ok ? (
              <CheckCircle2 className="size-4 text-emerald-600" aria-hidden="true" />
            ) : (
              <Clock className="size-4 text-muted-foreground" aria-hidden="true" />
            )}
            <span className="min-w-0 flex-1 truncate">
              {ACTION_LABELS[run.action] ?? run.action}
              {run.detail && !run.ok ? ` · ${run.detail}` : null}
            </span>
            <span className="text-muted-foreground text-xs">{shortDate(run.at)}</span>
          </li>
        ))}
        {runs.length === 0 ? <li className="px-4 py-6 text-muted-foreground text-sm">Запусков пока не было.</li> : null}
      </ul>
    </section>
  );
}
