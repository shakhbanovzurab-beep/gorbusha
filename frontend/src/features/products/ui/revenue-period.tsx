import { SegmentedControl } from "@/components/segmented-control";

import type { RevenuePeriod } from "../model/revenue";

const PERIODS: { key: RevenuePeriod; label: string }[] = [
  { key: "day", label: "День" },
  { key: "week", label: "Неделя" },
  { key: "month", label: "Месяц" },
  { key: "year", label: "Год" },
  { key: "all", label: "Всё время" },
];

/** The revenue window: a day, a week, 30 days, 12 months or all time. */
export function RevenuePeriodTabs({
  value,
  onChange,
}: {
  value: RevenuePeriod;
  onChange: (value: RevenuePeriod) => void;
}) {
  return <SegmentedControl label="Период выручки" value={value} onChange={onChange} options={PERIODS} />;
}
