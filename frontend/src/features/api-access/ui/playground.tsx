import { useState } from "react";

import { Play } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import type { ApiAccount, PlaygroundResult } from "../domain/contract";
import { json, statusTone } from "../domain/format";
import { useApiKeys, usePlayground } from "../model/use-api-access";
import { CodeBlock } from "./code-block";

/** Пробный запрос: тот же ключ, проверка прав и запись в журнал, что у внешнего сервиса. */
export function Playground({ account, path }: { account: ApiAccount; path: string }) {
  const keys = useApiKeys(account);
  const [keyId, setKeyId] = useState<string | null>(null);
  const [result, setResult] = useState<PlaygroundResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const active = keys.data?.find((key) => key.id === keyId) ?? keys.data?.find((key) => key.status === "active");
  const playground = usePlayground(account);
  const run = () => {
    if (!active) return;
    setError(null);
    playground.mutate(
      { keyId: active.id, path },
      {
        onSuccess: setResult,
        onError: (caught) => {
          setResult(null);
          setError(caught instanceof Error ? caught.message : "Запрос не удался");
        },
      },
    );
  };

  if (!keys.data?.length)
    return (
      <p className="rounded-lg border border-dashed p-3 text-muted-foreground text-sm">
        Создайте ключ, чтобы выполнить пробный запрос.
      </p>
    );

  return (
    <div className="flex flex-col gap-3 rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <Select value={active?.id ?? ""} onValueChange={setKeyId}>
          <SelectTrigger className="min-w-40 flex-1" aria-label="Ключ для запроса">
            <SelectValue placeholder="Ключ" />
          </SelectTrigger>
          <SelectContent>
            {keys.data.map((key) => (
              <SelectItem key={key.id} value={key.id} disabled={key.status !== "active"}>
                {key.name}
                {key.status !== "active" ? " (отозван)" : ""}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Button type="button" size="sm" onClick={run} disabled={playground.isPending || !active}>
          <Play data-icon="inline-start" />
          {playground.isPending ? "Выполняем…" : "Выполнить"}
        </Button>
      </div>
      {error ? <p className="text-destructive text-sm">{error}</p> : null}
      {result ? (
        <div className="flex flex-col gap-2">
          <p className="text-muted-foreground text-xs">
            <span className={`rounded px-1.5 py-0.5 font-medium ${statusTone(result.status)}`}>{result.status}</span>
            {` · ${result.durationMs} мс · ${result.requestId}`}
          </p>
          <CodeBlock code={json(result.body)} label="Ответ API" />
        </div>
      ) : null}
    </div>
  );
}
