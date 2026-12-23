"use client";

// Модуль грузится только лениво (lazyComponent в leo-artifacts): recharts — в отдельном чанке.
// react-doctor-disable-next-line react-doctor/prefer-dynamic-import
import { LabelList } from "recharts";

import { formatTick } from "../../domain/chart-values";

/* Значение у конца столбца: подпись recharts, когда столбцов немного (см. chart-layout). */

/** Значение у конца столбца. */
export function BarValues({ locale, horizontal }: { locale: string; horizontal: boolean }) {
  return (
    <LabelList
      position={horizontal ? "right" : "top"}
      fill="var(--muted-foreground)"
      stroke="none"
      fontSize={10}
      formatter={(value: unknown) => (typeof value === "number" ? formatTick(locale, value) : "")}
    />
  );
}
