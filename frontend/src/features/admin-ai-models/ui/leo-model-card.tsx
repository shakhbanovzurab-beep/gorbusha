"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { usePollingResource } from "@/hooks/use-polling-resource";

import type { AiModel, RoleDefault } from "../domain/contract";
import { formatInteger } from "../domain/format";
import { defaultOf } from "../domain/roles";
import { aiModelsResource } from "../model/ai-models-store";
import { chooseRoleModel, openRouterSource } from "../model/role-models";
import { DecisionModelField } from "./decision-model-field";
import { LeoTemperatureField } from "./leo-temperature-field";
import { OpenRouterModelPicker } from "./openrouter-model-picker";
import { PriceImportModelField } from "./price-import-model-field";

/** Leo's own model, the one the agent system reads the platform prompts with. */
export function LeoModelCard() {
  const state = usePollingResource(aiModelsResource);

  if (state.status === "loading")
    return (
      <Card aria-busy="true">
        <CardHeader>
          <CardTitle className="font-normal">Модели Leo и Studio</CardTitle>
          <CardDescription>
            Leo работает через OpenRouter; транскрибация встреч — отдельная модель Studio.
          </CardDescription>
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
  const transcript = defaultOf(defaults, "transcript");
  const byId = new Map(models.map((model) => [model.id, model]));
  const primary = current ? byId.get(current.model_id) : undefined;
  const chosen = (id: string | null | undefined) => {
    const model = id ? byId.get(id) : undefined;
    return model ? { openrouterId: model.openrouter_id, name: model.name } : null;
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2 font-normal">
          Модели Leo и Studio
          {primary ? <Badge variant="secondary">{primary.provider}</Badge> : null}
        </CardTitle>
        <CardDescription>
          Основная модель ведёт разговор и вызывает инструменты; запасная отвечает, если основная недоступна. Модель
          импорта дочитывает прайс-листы поставщиков и магазинов. Модели выбираются из списка OpenRouter.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <div className="flex min-w-0 flex-col gap-1.5">
            <Label htmlFor="leo-primary-model" className="text-xs">
              Основная модель
            </Label>
            <OpenRouterModelPicker
              id="leo-primary-model"
              label="Основная модель Leo"
              source={openRouterSource("text")}
              needsVision
              selected={chosen(current?.model_id)}
              onPick={(id) => (id ? void chooseRoleModel("leo_primary", id) : undefined)}
            />
          </div>
          <div className="flex min-w-0 flex-col gap-1.5">
            <Label htmlFor="leo-fallback-model" className="text-xs">
              Запасная модель
            </Label>
            <OpenRouterModelPicker
              id="leo-fallback-model"
              label="Запасная модель Leo"
              source={openRouterSource("text")}
              needsVision
              noneLabel="Нет"
              disabled={current === undefined}
              selected={chosen(current?.fallback_model_id)}
              onPick={(id) => void chooseRoleModel("leo_fallback", id)}
            />
          </div>
          <div className="flex min-w-0 flex-col gap-1.5">
            <Label htmlFor="transcript-model" className="text-xs">
              Транскрибация встреч (Studio)
            </Label>
            <OpenRouterModelPicker
              id="transcript-model"
              label="Модель транскрибации встреч"
              source={openRouterSource("transcription")}
              selected={chosen(transcript?.model_id)}
              onPick={(id) => (id ? void chooseRoleModel("transcript", id) : undefined)}
            />
          </div>
          <DecisionModelField />
          <PriceImportModelField models={models} defaults={defaults} />
          <LeoTemperatureField current={current} />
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
          <p className="text-muted-foreground text-sm">Основная модель Leo не выбрана.</p>
        )}
      </CardContent>
    </Card>
  );
}
