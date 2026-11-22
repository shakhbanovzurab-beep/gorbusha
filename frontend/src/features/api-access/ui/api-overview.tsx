import { Activity, AlertTriangle, KeyRound, Webhook } from "lucide-react";

import { StatCards } from "@/components/stat-cards";
import { Skeleton } from "@/components/ui/skeleton";

import type { ApiAccount } from "../domain/contract";
import { count } from "../domain/format";
import { useApiOverview } from "../model/use-api-access";

const SLOTS = Array.from({ length: 24 }, (_, index) => `hour-${index}`);

/** Сводка раздела: ключи, запросы, ошибки, вебхуки и столбики активности за сутки. */
export function ApiOverview({ account }: { account: ApiAccount }) {
  const overview = useApiOverview(account);
  if (!overview.data) return <Skeleton className="h-28 w-full" />;
  const data = overview.data;
  const max = Math.max(1, ...data.hourly);

  return (
    <div className="flex flex-col gap-3">
      <StatCards
        items={[
          {
            key: "keys",
            label: "Активные ключи",
            value: count(data.activeKeys),
            hint: data.telegramConnected ? "Telegram подключён" : "Telegram не подключён",
            icon: KeyRound,
          },
          {
            key: "requests",
            label: "Запросы за 24 часа",
            value: count(data.requests24h),
            hint: data.lastRequestAt ? "по всем ключам" : "пока не было",
            icon: Activity,
          },
          {
            key: "errors",
            label: "Ошибки за 24 часа",
            value: count(data.errors24h),
            hint: data.errors24h === 0 ? "всё отвечает" : "есть в журнале",
            icon: AlertTriangle,
          },
          {
            key: "webhooks",
            label: "Вебхука включено",
            value: count(data.webhookEndpoints),
            hint: "доставка событий",
            icon: Webhook,
          },
        ]}
      />
      <div className="flex items-end gap-1 rounded-lg border bg-muted/20 p-2" aria-hidden="true">
        {data.hourly.map((value, index) => (
          <span
            key={SLOTS[index]}
            className="min-h-0.5 flex-1 rounded-sm bg-foreground/25"
            style={{ height: `${Math.max(2, (value / max) * 28)}px` }}
          />
        ))}
      </div>
    </div>
  );
}
