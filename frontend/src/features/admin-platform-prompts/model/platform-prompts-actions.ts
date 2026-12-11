"use client";

import { toast } from "sonner";

import { ApiError } from "@/lib/api/errors";

import { platformPromptsApi } from "../api/platform-prompts-api";
import type { PlatformConfig, PlatformPromptsState, VersionSummary } from "../domain/contract";
import { publishProblem } from "../domain/platform-layer";
import { platformPromptsResource } from "./platform-prompts-store";
import { problemOf } from "./problem-description";

/** Сохраняет черновик и держит загруженное состояние в согласии с тем, что сохранил сервер. */
export async function persist(config: PlatformConfig) {
  const draft = await platformPromptsApi.saveDraft(config);
  platformPromptsResource.update((data) => ({ ...data, draft }));
}

// «Публиковать нечего» значит, что действующую версию уже сменили — например, в другой вкладке: экран её перечитывает.
function caughtUp(error: unknown) {
  if (error instanceof ApiError && error.code === "nothing_to_publish") void platformPromptsResource.refresh();
}

/* Действия на сервере с их тостами; каждое отдаёт новое состояние или null, если не вышло. */

/**
 * Правки применяются сразу (решение владельца, 2026-12-11): сохранённый черновик тут же публикуется новой версией.
 * Черновик, который сервер не опубликует (неанглийский текст, выход за бюджет), остаётся черновиком — экран
 * называет причину. «Публиковать нечего» значит, что черновик уже совпадает с действующей версией.
 */
export async function applyDraft(config: PlatformConfig): Promise<PlatformPromptsState | null> {
  await persist(config);
  if (publishProblem(config)) return null;
  try {
    return await platformPromptsApi.publish("Сохранено в админке", crypto.randomUUID());
  } catch (error) {
    if (error instanceof ApiError && error.code === "nothing_to_publish") return null;
    throw error;
  }
}

export async function restoreVersion(discard: () => Promise<void>, config: PlatformConfig, version: VersionSummary) {
  try {
    await discard();
    const state = await platformPromptsApi.restore(version.id, crypto.randomUUID());
    toast.success(`Восстановлена версия ${version.number}`, { description: "Она опубликована как новая версия." });
    return state;
  } catch (error) {
    caughtUp(error);
    toast.error("Не удалось откатить", { description: problemOf(error, config) });
    return null;
  }
}
