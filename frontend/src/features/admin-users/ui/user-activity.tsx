import type { ReactNode } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { deviceName } from "@/features/identity/domain/device-name";

import type { AdminUserCard } from "../domain/contract";
import { formatDateTime, formatUsd } from "../domain/format";
import { clientLabel, outcomeLabel } from "../domain/labels";
import { useDisplayZone } from "./use-display-zone";

type UserCard = AdminUserCard;

/** Расходы на ИИ за сегодня, неделю и месяц делового пояса платформы (ADR 0058), в обоих домах. */
export function SpendCard({ spend }: { spend: UserCard["spend"] }) {
  const { label } = useDisplayZone();
  const rows = [
    ["Сегодня", spend.today_usd],
    ["Неделя", spend.week_usd],
    ["Месяц", spend.month_usd],
  ] as const;
  return (
    <Card className="h-fit">
      <CardHeader>
        <CardTitle>Расходы на ИИ</CardTitle>
        <CardDescription>Себестоимость вызовов моделей, сутки и месяцы по {label}.</CardDescription>
      </CardHeader>
      <CardContent>
        <dl className="flex flex-col gap-2">
          {rows.map(([label, amount]) => (
            <div key={label} className="flex items-baseline justify-between gap-4">
              <dt className="text-muted-foreground text-sm">{label}</dt>
              <dd className="font-medium tabular-nums">{formatUsd(amount)}</dd>
            </div>
          ))}
        </dl>
      </CardContent>
    </Card>
  );
}

/** Карточка с журналом: таблица на широком экране, карточки на узком. */
function ActivityCard({
  title,
  description,
  columns,
  rows,
  mobile,
}: {
  title: string;
  description: string;
  columns: readonly string[];
  rows: ReactNode[];
  mobile: ReactNode;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      {rows.length ? (
        <>
          <CardContent className="flex flex-col gap-2 md:hidden">{mobile}</CardContent>
          <CardContent className="hidden px-0 md:block">
            <Table>
              <TableHeader>
                <TableRow>
                  {columns.map((column) => (
                    <TableHead key={column} className="first:ps-6 last:pe-6">
                      {column}
                    </TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>{rows}</TableBody>
            </Table>
          </CardContent>
        </>
      ) : null}
    </Card>
  );
}

function MobileFacts({ items }: { items: { label: string; value: ReactNode }[] }) {
  return (
    <dl className="grid grid-cols-2 gap-x-3 gap-y-1.5 text-xs">
      {items.map((item) => (
        <div key={item.label} className="flex min-w-0 flex-col gap-0.5">
          <dt className="text-muted-foreground">{item.label}</dt>
          <dd className="min-w-0 break-words tabular-nums">{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Открытые сессии: устройство, адрес и когда им пользовались. */
export function SessionsCard({ sessions }: { sessions: UserCard["sessions"] }) {
  const shown = useDisplayZone();
  return (
    <ActivityCard
      title="Сессии"
      description={sessions.length ? "Открытые сейчас, последние сверху." : "Открытых сессий нет."}
      columns={["Устройство", "Адрес", "Открыта", "Последнее использование"]}
      mobile={sessions.map((session) => (
        <div key={session.id} className="rounded-lg border p-3">
          <p className="mb-2 truncate font-medium text-sm" title={session.device_label ?? undefined}>
            {deviceName(session.device_label) ?? clientLabel(session.client_kind)}
          </p>
          <MobileFacts
            items={[
              { label: "Адрес", value: <span className="font-mono">{session.ip ?? "—"}</span> },
              { label: "Открыта", value: formatDateTime(session.created_at, shown) },
              { label: "Последнее использование", value: formatDateTime(session.last_used_at, shown) },
            ]}
          />
        </div>
      ))}
      rows={sessions.map((session) => (
        <TableRow key={session.id}>
          <TableCell className="max-w-64 truncate ps-6" title={session.device_label ?? undefined}>
            {deviceName(session.device_label) ?? clientLabel(session.client_kind)}
          </TableCell>
          <TableCell className="font-mono text-xs">{session.ip ?? "—"}</TableCell>
          <TableCell className="tabular-nums">{formatDateTime(session.created_at, shown)}</TableCell>
          <TableCell className="pe-6 tabular-nums">{formatDateTime(session.last_used_at, shown)}</TableCell>
        </TableRow>
      ))}
    />
  );
}

/** Последние попытки входа и чем они кончились. */
export function SignInsCard({ signIns }: { signIns: UserCard["sign_ins"] }) {
  const shown = useDisplayZone();
  return (
    <ActivityCard
      title="Последние входы"
      description={signIns.length ? "Попытки входа, последние сверху." : "Попыток входа не было."}
      columns={["Когда", "Итог", "Откуда", "Адрес"]}
      mobile={signIns.map((attempt) => (
        <div key={`${attempt.created_at}-${attempt.outcome}`} className="rounded-lg border p-3">
          <p className="mb-2 font-medium text-sm tabular-nums">{formatDateTime(attempt.created_at, shown)}</p>
          <MobileFacts
            items={[
              { label: "Итог", value: outcomeLabel(attempt.outcome) },
              { label: "Откуда", value: clientLabel(attempt.client_kind) },
              { label: "Адрес", value: <span className="font-mono">{attempt.ip ?? "—"}</span> },
            ]}
          />
        </div>
      ))}
      rows={signIns.map((attempt) => (
        <TableRow key={`${attempt.created_at}-${attempt.outcome}`}>
          <TableCell className="ps-6 tabular-nums">{formatDateTime(attempt.created_at, shown)}</TableCell>
          <TableCell>{outcomeLabel(attempt.outcome)}</TableCell>
          <TableCell>{clientLabel(attempt.client_kind)}</TableCell>
          <TableCell className="pe-6 font-mono text-xs">{attempt.ip ?? "—"}</TableCell>
        </TableRow>
      ))}
    />
  );
}
