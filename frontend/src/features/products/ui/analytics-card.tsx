import type { ReactNode } from "react";

import { cn } from "cn";

import { Card } from "@/components/ui/card";

/** A chart tile with a title, a short explanation and the chart. */
export function AnalyticsCard({
  title,
  hint,
  children,
  className,
}: {
  title: string;
  hint: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <Card className={cn("flex min-h-0 flex-col gap-3 p-4", className)}>
      <div className="flex flex-col gap-0.5">
        <h2 className="font-medium text-sm">{title}</h2>
        <p className="text-muted-foreground text-xs">{hint}</p>
      </div>
      <div className="min-h-0 flex-1">{children}</div>
    </Card>
  );
}

/** One number in the top row. */
export function KpiCard({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <Card className="gap-1 p-4">
      <p className="text-muted-foreground text-xs">{label}</p>
      <p className="font-semibold text-2xl tabular-nums">{value}</p>
      {hint ? <p className="text-muted-foreground text-xs">{hint}</p> : null}
    </Card>
  );
}
