"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Skeleton } from "@/components/ui/skeleton";
import { usePollingResource } from "@/hooks/use-polling-resource";

import type { AiModel, RoleDefault } from "../domain/contract";
import { formatInteger } from "../domain/format";
import { candidatesFor, defaultOf, transcriptCandidates } from "../domain/roles";
import { aiModelsResource, setRoleDefault } from "../model/ai-models-store";

const NONE = "";

/** Leo's own model, the one the agent system reads the platform prompts with. */
export function LeoModelCard() {
  const state = usePollingResource(aiModelsResource);

  if (state.status === "loading")
    return (
      <Card aria-busy="true">
        <CardHeader>
          <CardTitle className="font-normal">Модели Leo и Studio</CardTitle>
          <CardDescription>Leo работает через OpenRouter; транскрибация встреч — отдельная модель Studio.</CardDescription>
        </CardHeader>
        <CardContent>
          <Skeleton className="h-20 rounded-lg" />
        </CardContent>
      </Card>
    );

  if (state.status === "error")
    return (
      <Card>
        <CardHeader>
          <CardTitle className="font-normal">Модель Leo</CardTitle>
          <CardDescription className="text-destructive">{state.message}</CardDescription>
        </CardHeader>
        <CardContent>
          <Button type="button" variant="outline" size="sm" onClick={() => void aiModelsResource.refresh()}>
            Повторить
          </Button>
        </CardContent>
      </Card>
    );

  const { models, defaults } = state.data;
  return <LeoModelFields models={models} defaults={defaults} />;
}

function LeoModelFields({ models, defaults }: { models: AiModel[]; defaults: RoleDefault[] }) {
  const current = defaultOf(defaults, "leo");
  const candidates = candidatesFor(models, true);
  const primary = candidates.find((model) => model.id === current?.model_id);
  const fallbacks = candidates.filter((model) => model.id !== current?.model_id);
  const transcript = defaultOf(defaults, "transcript");
  const transcribers = transcriptCandidates(models);

  const change = (modelId: string, fallbackId: string | null) => void setRoleDefault("leo", modelId, fallbackId);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2 font-normal">
          Модели Leo и Studio
          {primary ? <Badge variant="secondary">{primary.provider}</Badge> : null}
        </CardTitle>
        <CardDescription>
          Основная модель ведёт разговор и вызывает инструменты; запасная отвечает, если основная недоступна.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="grid gap-3 md:grid-cols-3">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="leo-primary-model" className="text-xs">
              Основная модель
            </Label>
            <NativeSelect
              id="leo-primary-model"
              aria-label="Основная модель Leo"
              value={current?.model_id ?? NONE}
              onChange={(event) => {
                const chosen = event.currentTarget.value;
                const fallback = current?.fallback_model_id === chosen ? null : (current?.fallback_model_id ?? null);
                if (chosen) change(chosen, fallback);
              }}
              disabled={candidates.length === 0}
            >
              {current ? null : <NativeSelectOption value={NONE}>Не выбрана</NativeSelectOption>}
              {candidates.map((model) => (
                <NativeSelectOption key={model.id} value={model.id}>
                  {model.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="leo-fallback-model" className="text-xs">
              Запасная модель
            </Label>
            <NativeSelect
              id="leo-fallback-model"
              aria-label="Запасная модель Leo"
              value={current?.fallback_model_id ?? NONE}
              onChange={(event) => (current ? change(current.model_id, event.currentTarget.value || null) : undefined)}
              disabled={current === undefined}
            >
              <NativeSelectOption value={NONE}>Нет</NativeSelectOption>
              {fallbacks.map((model) => (
                <NativeSelectOption key={model.id} value={model.id}>
                  {model.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="transcript-model" className="text-xs">
              Транскрибация встреч (Studio)
            </Label>
            <NativeSelect
              id="transcript-model"
              aria-label="Модель транскрибации встреч"
              value={transcript?.model_id ?? NONE}
              onChange={(event) =>
                event.currentTarget.value
                  ? void setRoleDefault("transcript", event.currentTarget.value, null)
                  : undefined
              }
              disabled={transcribers.length === 0}
            >
              {transcript ? null : <NativeSelectOption value={NONE}>Не выбрана</NativeSelectOption>}
              {transcribers.map((model) => (
                <NativeSelectOption key={model.id} value={model.id}>
                  {model.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </div>
        </div>

        {primary ? (
          <dl className="grid grid-cols-2 gap-3 rounded-lg border bg-muted/30 px-3 py-2.5 text-sm sm:grid-cols-4">
            <div className="flex flex-col gap-0.5">
              <dt className="text-muted-foreground text-xs">Провайдер</dt>
              <dd className="truncate font-medium">{primary.provider}</dd>
            </div>
            <div className="flex flex-col gap-0.5">
              <dt className="text-muted-foreground text-xs">Контекст</dt>
              <dd className="tabular-nums">{formatInteger(primary.context_length)}</dd>
            </div>
            <div className="flex flex-col gap-0.5">
              <dt className="text-muted-foreground text-xs">Макс. ответ</dt>
              <dd className="tabular-nums">{formatInteger(primary.max_output_tokens)}</dd>
            </div>
            <div className="flex flex-col gap-0.5">
              <dt className="text-muted-foreground text-xs">OpenRouter ID</dt>
              <dd className="truncate font-mono text-xs" title={primary.openrouter_id}>
                {primary.openrouter_id}
              </dd>
            </div>
          </dl>
        ) : (
          <p className="text-muted-foreground text-sm">Нет включённых стандартных моделей с поддержкой изображений.</p>
        )}
      </CardContent>
    </Card>
  );
}
