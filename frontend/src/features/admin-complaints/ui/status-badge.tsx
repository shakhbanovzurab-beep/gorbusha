import { cn } from "cn";

import type { ComplaintStatus } from "../domain/complaint";
import { STATUS_LABELS, STATUS_STYLE } from "../domain/labels";

export function ComplaintStatusBadge({ status, className }: { status: string; className?: string }) {
  const known = (STATUS_LABELS[status as ComplaintStatus] ? status : "new") as ComplaintStatus;
  return (
    <span
      className={cn(
        "inline-flex w-fit items-center rounded-md border px-1.5 py-0.5 text-xs",
        STATUS_STYLE[known],
        className,
      )}
    >
      {STATUS_LABELS[known]}
    </span>
  );
}
