"use client";

import { SegmentedControl } from "@/components/segmented-control";

import { DASHBOARD_PERIODS, type DashboardPeriod } from "../model/ecosystem-types";

/** The dashboard window: order-based numbers follow it; the store, supplier and catalogue counts are snapshots. */
export function PeriodTabs({
  value,
  onChange,
}: {
  value: DashboardPeriod;
  onChange: (period: DashboardPeriod) => void;
}) {
  return <SegmentedControl label="Период" value={value} onChange={onChange} options={DASHBOARD_PERIODS} />;
}
