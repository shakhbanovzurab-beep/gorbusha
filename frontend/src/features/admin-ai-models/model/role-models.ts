"use client";

import { useQuery } from "@tanstack/react-query";
import { toast } from "sonner";

import { aiModelsApi } from "../api/ai-models-api";
import type { AiModel, OpenRouterOutput } from "../domain/contract";
import { defaultOf } from "../domain/roles";
import { aiModelsResource } from "./ai-models-store";
import { problemOf } from "./problem-description";

/** Список OpenRouter читается при открытии выбора и живёт пять минут, как кэш списка на сервере. */
export function useOpenRouterModels(output: OpenRouterOutput, enabled: boolean) {
  return useQuery({
    queryKey: ["admin", "openrouter-models", output],
    queryFn: () => aiModelsApi.openrouter(output),
    enabled,
    staleTime: 5 * 60_000,
  });
}

/** Куда ставится выбранная модель: основная и запасная Leo, модель транскрибации встреч. */
export type RoleSlot = "leo_primary" | "leo_fallback" | "transcript";

/**
 * Модель из списка OpenRouter становится моделью роли: её нет в каталоге — она добавляется стандартной
 * (умолчание роли бывает только стандартным), выключена — включается, затем назначается роли.
 */
async function catalogued(openrouterId: string, models: AiModel[]): Promise<string> {
  const known = models.find((model) => model.openrouter_id === openrouterId);
  const model = known ?? (await aiModelsApi.add(openrouterId, "standard"));
  if (!model.enabled) await aiModelsApi.switch(model.id, true);
  return model.id;
}

/** Назначает роли модель OpenRouter по её id; null у запасной Leo — убрать запасную. */
export async function chooseRoleModel(slot: RoleSlot, openrouterId: string | null) {
  const snapshot = aiModelsResource.getSnapshot();
  if (snapshot.status !== "ready") return;
  const { models, defaults } = snapshot.data;
  const leo = defaultOf(defaults, "leo");
  try {
    const id = openrouterId === null ? null : await catalogued(openrouterId, models);
    if (slot === "transcript" && id) await aiModelsApi.setDefault("transcript", id, null);
    if (slot === "leo_primary" && id) {
      const fallback = leo?.fallback_model_id === id ? null : (leo?.fallback_model_id ?? null);
      await aiModelsApi.setDefault("leo", id, fallback);
    }
    if (slot === "leo_fallback") {
      if (!leo) throw new Error("Сначала выберите основную модель Leo.");
      await aiModelsApi.setDefault("leo", leo.model_id, id);
    }
    toast.success("Модель назначена");
  } catch (error) {
    toast.error("Не удалось назначить модель", { description: problemOf(error) });
  } finally {
    await aiModelsResource.refresh();
  }
}
