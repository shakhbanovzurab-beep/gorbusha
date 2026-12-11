"use client";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { businessZoneLabel, useBusinessZone } from "@/features/admin-sign-in/model/business-zone";
import { lazyComponent } from "@/lib/lazy-component";

import type { DailySpend } from "../domain/contract";
import { formatLongDate, formatUsd } from "../domain/format";

const SpendAreaChart = lazyComponent(
  () => import("./spend-area-chart").then((chartModule) => chartModule.SpendAreaChart),
  {
    loading: () => <Skeleton className="h-64 w-full" />,
  },
);

export function SpendChart({ daily }: { daily: DailySpend[] }) {
  const total = daily.reduce((sum, day) => sum + day.cost, 0);
  const zone = businessZoneLabel(useBusinessZone());

  return (
    <Card className="h-full">
      <CardHeader>
        <CardTitle className="font-normal">Расход за 30 дней</CardTitle>
        <CardDescription>
          Всего <span className="text-foreground tabular-nums">{formatUsd(total)}</span>, по дням ({zone})
        </CardDescription>
      </CardHeader>
      <CardContent>
        {total > 0 ? (
          <>
            <SpendAreaChart daily={daily} />
            {/* sr-only на самой таблице не сжимает её: высота таблицы — лишь минимум, и 30 строк удлиняли страницу. */}
            <div className="sr-only">
              <table>
                <caption>Расход по дням</caption>
                <thead>
                  <tr>
                    <th scope="col">Дата</th>
                    <th scope="col">Расход</th>
                  </tr>
                </thead>
                <tbody>
                  {daily.map((day) => (
                    <tr key={day.date}>
                      <td>{formatLongDate(day.date)}</td>
                      <td>{formatUsd(day.cost)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <p className="flex h-64 items-center justify-center text-muted-foreground text-sm">
            За последние 30 дней расходов не было.
          </p>
        )}
      </CardContent>
    </Card>
  );
}
