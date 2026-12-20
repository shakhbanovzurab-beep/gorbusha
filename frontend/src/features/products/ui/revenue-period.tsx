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
  return (
    <div className="grid w-full grid-cols-3 gap-0.5 rounded-lg border border-border bg-muted/50 p-0.5 sm:inline-flex sm:h-8 sm:w-auto sm:items-center dark:border-input">
      {PERIODS.map((period) => (
        <button
          key={period.key}
          type="button"
          onClick={() => onChange(period.key)}
          className={
            value === period.key
              ? "h-8 rounded-md bg-background px-2.5 font-medium text-sm shadow-xs sm:h-full sm:px-3"
              : "h-8 rounded-md px-2.5 text-muted-foreground text-sm hover:text-foreground sm:h-full sm:px-3"
          }
        >
          {period.label}
        </button>
      ))}
    </div>
  );
}
