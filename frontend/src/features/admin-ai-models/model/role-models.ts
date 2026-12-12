"use client";

import { useQuery } from "@tanstack/react-query";
import { toast } from "sonner";

import { aiModelsApi } from "../api/ai-models-api";
import type { AiModel, OpenRouterOutput, PickerSource } from "../domain/contract";
import { defaultOf } from "../domain/roles";
import { aiModelsResource } from "./ai-models-store";
import { problemOf } from "./problem-description";

/** Список читается при открытии выбора и живёт пять минут, как кэш списка OpenRouter на сервере. */
export function usePickerModels(source: PickerSource, enabled: boolean) {
  return useQuery({ queryKey: source.key, queryFn: source.load, enabled, staleTime: 5 * 60_000 });
}

/** Модели OpenRouter с этим выходом: текстовые — для Leo, транскрибации — для встреч. */
export function openRouterSource(output: OpenRouterOutput): PickerSource {
  return { key: ["admin", "openrouter-models", output], load: () => aiModelsApi.openrouter(output) };
}

/** Куда ставится выбранная модель: основная и запасная Leo, транскрибация встреч, импорт прайсов. */
export type RoleSlot = "leo_primary" | "leo_fallback" | "transcript" | "price_import";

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
    if (slot === "price_import" && id) {
      // Запасная модель импорта остаётся, пока она не совпала с новой основной.
      const spare = defaultOf(defaults, "price_import")?.fallback_model_id ?? null;
      await aiModelsApi.setDefault("price_import", id, spare === id ? null : spare);
    }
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
