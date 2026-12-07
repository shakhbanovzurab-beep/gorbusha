import type { StorePeriod } from "../model/report";

const PERIODS: { key: StorePeriod; label: string }[] = [
  { key: "1", label: "День" },
  { key: "7", label: "7 дней" },
  { key: "30", label: "30 дней" },
  { key: "90", label: "90 дней" },
  { key: "365", label: "Год" },
  { key: "all", label: "Всё время" },
];

/** The shop's purchasing window. */
export function StorePeriodTabs({ value, onChange }: { value: StorePeriod; onChange: (value: StorePeriod) => void }) {
  return (
    <div className="flex h-8 max-w-full items-center gap-0.5 overflow-x-auto rounded-lg border border-border bg-muted/50 p-0.5 dark:border-input">
      {PERIODS.map((period) => (
        <button
          key={period.key}
          type="button"
          onClick={() => onChange(period.key)}
          className={
            value === period.key
              ? "h-full shrink-0 rounded-md bg-background px-3 font-medium text-sm shadow-xs"
              : "h-full shrink-0 rounded-md px-3 text-muted-foreground text-sm hover:text-foreground"
          }
        >
          {period.label}
        </button>
      ))}
    </div>
  );
}
