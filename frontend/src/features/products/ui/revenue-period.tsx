import type { RevenuePeriod } from "../model/revenue";

const PERIODS: { key: RevenuePeriod; label: string }[] = [
  { key: "day", label: "День" },
  { key: "week", label: "Неделя" },
  { key: "month", label: "Месяц" },
  { key: "year", label: "Год" },
];

/** The revenue window: a day, a week, 30 days or 12 months. */
export function RevenuePeriodTabs({
  value,
  onChange,
}: {
  value: RevenuePeriod;
  onChange: (value: RevenuePeriod) => void;
}) {
  return (
    <div className="inline-flex h-8 items-center gap-0.5 rounded-lg border border-border bg-muted/50 p-0.5 dark:border-input">
      {PERIODS.map((period) => (
        <button
          key={period.key}
          type="button"
          onClick={() => onChange(period.key)}
          className={
            value === period.key
              ? "h-full rounded-md bg-background px-3 font-medium text-sm shadow-xs"
              : "h-full rounded-md px-3 text-muted-foreground text-sm hover:text-foreground"
          }
        >
          {period.label}
        </button>
      ))}
    </div>
  );
}
