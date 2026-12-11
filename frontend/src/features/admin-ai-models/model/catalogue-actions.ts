"use client";

import { toast } from "sonner";

import { aiModelsApi } from "../api/ai-models-api";
import type { ConnectionCheckResponse } from "../domain/contract";
import { problemMessage, problemText } from "../domain/problems";
import { aiModelsResource } from "./ai-models-store";
import { problemOf } from "./problem-description";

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
