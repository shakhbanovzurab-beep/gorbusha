import { SegmentedControl } from "@/components/segmented-control";

import type { StorePeriod } from "../model/report";

const PERIODS: { key: StorePeriod; label: string }[] = [
  { key: "1", label: "День" },
  { key: "7", label: "Неделя" },
  { key: "30", label: "Месяц" },
  { key: "365", label: "Год" },
  { key: "all", label: "Всё время" },
];

/** The shop's purchasing window. */
export function StorePeriodTabs({ value, onChange }: { value: StorePeriod; onChange: (value: StorePeriod) => void }) {
  return <SegmentedControl label="Период закупок" value={value} onChange={onChange} options={PERIODS} />;
}
