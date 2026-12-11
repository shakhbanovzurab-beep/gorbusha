"use client";

import { Label } from "@/components/ui/label";

import { decisionSource, useChooseDecisionModel, useDecisionModel } from "../model/decision-model";
import { OpenRouterModelPicker } from "./openrouter-model-picker";

// Пороги решений откалиброваны под эту версию Jev (ADR 0069); при другой модели они остаются прежними.
const CALIBRATED_FOR = "typesafe/jev-1.13";

/** Модель решений Leo: выбор из списка OpenRouter с выходом decisions, только с нулевым хранением данных. */
export function DecisionModelField() {
  const current = useDecisionModel();
  const choose = useChooseDecisionModel();
  const model = current.data?.model ?? null;

  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <Label htmlFor="decision-model" className="text-xs">
        Решения
      </Label>
      <OpenRouterModelPicker
        id="decision-model"
        label="Модель решений Leo"
        source={decisionSource}
        disabled={current.isPending || choose.isPending}
        selected={model ? { openrouterId: model, name: model } : null}
        onPick={(id) => (id ? choose.mutate(id) : undefined)}
      />
      <p className="text-muted-foreground text-xs">
        {current.data && !current.data.zero_retention
          ? "Нулевое хранение не подтверждено: решения принимают правила. "
          : null}
        {model && model !== CALIBRATED_FOR ? `Пороги подобраны под ${CALIBRATED_FOR}.` : null}
      </p>
    </div>
  );
}
