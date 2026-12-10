"use client";

import { toast } from "sonner";

import { aiModelsApi } from "../api/ai-models-api";
import type { ConnectionCheckResponse, Tier, TierDecision } from "../domain/contract";
import { problemMessage, problemText } from "../domain/problems";
import { aiModelsResource, replaceModel } from "./ai-models-store";
import { problemOf } from "./problem-description";

export type AddAssignment = "none" | "leo_primary" | "leo_fallback" | "transcript";

async function assign(addedId: string, assignment: AddAssignment): Promise<string | null> {
  if (assignment === "none") return null;
  const snapshot = aiModelsResource.getSnapshot();
  if (snapshot.status !== "ready") return null;
  const leo = snapshot.data.defaults.find((item) => item.role === "leo");
  if (assignment === "leo_fallback" && !leo) return "Сначала назначьте основную модель Leo.";
  await aiModelsApi.switch(addedId, true);
  if (assignment === "transcript") {
    await aiModelsApi.setDefault("transcript", addedId, null);
    return null;
  }
  const fallback = assignment === "leo_primary" && leo?.fallback_model_id !== addedId ? leo?.fallback_model_id ?? null : null;
  await aiModelsApi.setDefault("leo", assignment === "leo_primary" ? addedId : (leo?.model_id ?? ""), fallback);
  return null;
}

/** Adds an OpenRouter model and, when asked, assigns it to Leo or Studio's transcription role. */
export async function addModel(
  openrouterId: string,
  tier: Tier | null,
  assignment: AddAssignment = "none",
): Promise<string | null> {
  try {
    const added = await aiModelsApi.add(openrouterId.trim(), tier);
    const failed = await assign(added.id, assignment);
    await aiModelsResource.refresh();
    toast.success("Модель добавлена", {
      description:
        failed ??
        (assignment === "none"
          ? "Она выключена: включите её, когда будете готовы."
          : "Она включена и назначена выбранной роли."),
    });
    return failed;
  } catch (error) {
    return problemMessage(error);
  }
}

/** Убирает выключенную модель, которую не держит ни одна роль. */
export async function retireModel(id: string) {
  try {
    await aiModelsApi.retire(id);
    aiModelsResource.update((data) => ({ ...data, models: data.models.filter((model) => model.id !== id) }));
  } catch (error) {
    toast.error("Не удалось убрать модель", { description: problemOf(error) });
  }
}

/** Подтверждает или отклоняет уровень, который предлагает цена; списанное не пересчитывается. */
export async function decideTier(id: string, decision: TierDecision) {
  try {
    replaceModel(await aiModelsApi.decideTier(id, decision));
  } catch (error) {
    toast.error("Не удалось сохранить решение", { description: problemOf(error) });
  }
}

/** Checks and stores an OpenRouter token; the screen reloads with the fresh balance. */
export async function connectProvider(apiKey: string): Promise<string | null> {
  try {
    await aiModelsApi.connectProvider(apiKey.trim());
    await aiModelsResource.refresh();
    toast.success("Ключ OpenRouter подключён");
    return null;
  } catch (error) {
    return problemMessage(error);
  }
}

/** Просит сервер спросить баланс OpenRouter сейчас и перечитывает экран. */
export async function checkConnection(): Promise<ConnectionCheckResponse | null> {
  try {
    const result = await aiModelsApi.check();
    if (result.ok) toast.success("OpenRouter доступен");
    else toast.error("Подключение не работает", { description: problemText(result.code) });
    void aiModelsResource.refresh();
    return result;
  } catch (error) {
    toast.error("Не удалось проверить подключение", { description: problemOf(error) });
    return null;
  }
}
