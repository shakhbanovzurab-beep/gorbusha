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
  return (
    <div className="grid w-full grid-cols-2 gap-0.5 rounded-lg border border-border bg-muted/50 p-0.5 sm:inline-flex sm:h-8 sm:w-auto sm:items-center dark:border-input">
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
