import { cn } from "cn";

import { Badge } from "@/components/ui/badge";

import { STORE_STATUS_DOT, STORE_STATUS_LABELS, STORE_STATUS_STYLE, type StoreStatus } from "../domain/store";

/** The lifecycle of a shop as a coloured badge with a dot. */
export function StoreStatusBadge({ status, className }: { status: StoreStatus; className?: string }) {
  return (
    <Badge variant="outline" className={cn("gap-1.5 font-normal", STORE_STATUS_STYLE[status], className)}>
      <span className={cn("size-1.5 rounded-full", STORE_STATUS_DOT[status])} aria-hidden="true" />
      {STORE_STATUS_LABELS[status]}
    </Badge>
  );
}
