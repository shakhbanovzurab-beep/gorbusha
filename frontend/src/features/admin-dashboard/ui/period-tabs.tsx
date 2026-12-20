"use client";

import { cn } from "cn";

import { DASHBOARD_PERIODS, type DashboardPeriod } from "../model/ecosystem-types";

/** The dashboard window: order-based numbers follow it; the store, supplier and catalogue counts are snapshots. */
export function PeriodTabs({
  value,
  onChange,
}: {
  value: DashboardPeriod;
  onChange: (period: DashboardPeriod) => void;
}) {
  return (
    <div className="grid w-full grid-cols-2 gap-0.5 rounded-lg border border-border bg-muted/50 p-0.5 sm:inline-flex sm:h-8 sm:w-auto sm:items-center">
      {DASHBOARD_PERIODS.map((period) => (
        <button
          key={period.key}
          type="button"
          onClick={() => onChange(period.key)}
          className={cn(
            "h-8 rounded-md px-2.5 text-sm transition-colors sm:h-full sm:px-3",
            value === period.key
              ? "bg-background font-medium text-foreground shadow-xs"
              : "text-muted-foreground hover:text-foreground",
          )}
        >
          {period.label}
        </button>
      ))}
    </div>
  );
}
