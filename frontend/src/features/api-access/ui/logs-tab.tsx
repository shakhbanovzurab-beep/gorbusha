import { useState } from "react";

import { RefreshCw, Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useIsMobile } from "@/hooks/use-mobile";

import type { ApiAccount, ApiLogsFilter } from "../domain/contract";
import { moment, statusTone } from "../domain/format";
import { useApiKeys, useApiLogs } from "../model/use-api-access";

/** Журнал внешних запросов: кто, что и когда вызвал, с кодом ответа и id для поддержки. */
export function LogsTab({ account }: { account: ApiAccount }) {
  const mobile = useIsMobile();
  const [filter, setFilter] = useState<ApiLogsFilter>({ keyId: null, status: "all", search: "" });
  const [search, setSearch] = useState("");
  const keys = useApiKeys(account);
  const logs = useApiLogs(account, { ...filter, search });

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-0 flex-1 basis-full sm:min-w-40">
          <Search className="pointer-events-none absolute top-1/2 start-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Путь, метод или ключ"
            className="ps-8"
            aria-label="Поиск по журналу"
          />
        </div>
        <Select
          value={filter.status}
          onValueChange={(value) => setFilter({ ...filter, status: value as ApiLogsFilter["status"] })}
        >
          <SelectTrigger className="w-full sm:w-36" aria-label="Статус">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Все ответы</SelectItem>
            <SelectItem value="success">Успешные</SelectItem>
            <SelectItem value="error">С ошибкой</SelectItem>
          </SelectContent>
        </Select>
        <Select
          value={filter.keyId ?? "all"}
          onValueChange={(value) => setFilter({ ...filter, keyId: value === "all" ? null : value })}
        >
          <SelectTrigger className="w-full sm:w-44" aria-label="Ключ">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Все ключи</SelectItem>
            {(keys.data ?? []).map((key) => (
              <SelectItem key={key.id} value={key.id}>
                {key.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Button
          type="button"
          variant="outline"
          size="icon-sm"
          aria-label="Обновить журнал"
          onClick={() => void logs.refetch()}
        >
          <RefreshCw />
        </Button>
      </div>

      {logs.data ? (
        <p className="text-muted-foreground text-xs">
          Запросов: {logs.data.totals.requests.toLocaleString("ru-RU")} · ошибок:{" "}
          {logs.data.totals.errors.toLocaleString("ru-RU")} · показаны последние {logs.data.items.length}
        </p>
      ) : null}

      {logs.isPending ? <Skeleton className="h-40 w-full" /> : null}
      {logs.data && logs.data.items.length === 0 ? (
        <p className="rounded-lg border border-dashed p-4 text-muted-foreground text-sm">
          По этим условиям запросов нет.
        </p>
      ) : null}
      {logs.data && logs.data.items.length > 0 && mobile ? (
        <ul className="flex flex-col gap-2">
          {logs.data.items.map((log) => (
            <li key={log.id} className="rounded-lg border bg-card p-3 text-sm">
              <div className="flex items-start justify-between gap-2">
                <span className="min-w-0 break-all font-mono text-xs">
                  <span className="text-muted-foreground">{log.method}</span> {log.path}
                </span>
                <span className={`shrink-0 rounded px-1.5 py-0.5 font-medium text-xs ${statusTone(log.status)}`}>
                  {log.status}
                </span>
              </div>
              {log.errorCode ? <p className="mt-1 text-destructive text-xs">{log.errorCode}</p> : null}
              <p className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-muted-foreground text-xs">
                <span className="whitespace-nowrap">{moment(log.at)}</span>
                <span>· {log.durationMs} мс</span>
                <span className="min-w-0 break-all">· {log.keyName}</span>
              </p>
            </li>
          ))}
        </ul>
      ) : null}
      {logs.data && logs.data.items.length > 0 && !mobile ? (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full min-w-[42rem] text-sm">
            <thead className="bg-muted/40 text-muted-foreground text-xs">
              <tr>
                <th className="px-3 py-1.5 text-start font-medium">Когда</th>
                <th className="px-3 py-1.5 text-start font-medium">Запрос</th>
                <th className="px-3 py-1.5 text-end font-medium">Ответ</th>
                <th className="px-3 py-1.5 text-end font-medium">Время</th>
                <th className="px-3 py-1.5 text-start font-medium">Ключ</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {logs.data.items.map((log) => (
                <tr key={log.id}>
                  <td className="whitespace-nowrap px-3 py-1.5 text-muted-foreground text-xs">{moment(log.at)}</td>
                  <td className="max-w-64 px-3 py-1.5">
                    <span className="font-mono text-xs">
                      <span className="text-muted-foreground">{log.method}</span> {log.path}
                    </span>
                    {log.errorCode ? <span className="block text-destructive text-xs">{log.errorCode}</span> : null}
                  </td>
                  <td className="px-3 py-1.5 text-end">
                    <span className={`rounded px-1.5 py-0.5 font-medium text-xs ${statusTone(log.status)}`}>
                      {log.status}
                    </span>
                  </td>
                  <td className="px-3 py-1.5 text-end text-muted-foreground text-xs tabular-nums">
                    {log.durationMs} мс
                  </td>
                  <td className="max-w-32 truncate px-3 py-1.5 text-xs" title={log.keyName}>
                    {log.keyName}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}
