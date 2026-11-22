import { cn } from "cn";
import { useTranslations } from "use-intl";

import { Badge } from "@/components/ui/badge";

import type { PriceStatus } from "../domain/contracts";

const DOT: Record<PriceStatus, string> = {
  processing: "bg-amber-500 animate-pulse",
  ready: "bg-emerald-500",
  failed: "bg-destructive",
};

/** A price list's place in the import: still parsing, ready to compare, or broken. */
export function PriceStatusBadge({ status }: { status: PriceStatus }) {
  const t = useTranslations("prices");
  return (
    <Badge variant="outline" className="gap-1.5 font-normal text-muted-foreground">
      <span className={cn("size-1.5 rounded-full", DOT[status])} aria-hidden="true" />
      {t(`status.${status}`)}
    </Badge>
  );
}
