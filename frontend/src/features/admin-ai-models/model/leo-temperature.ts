"use client";

import { toast } from "sonner";

import { aiModelsApi } from "../api/ai-models-api";
import { parseTemperature } from "../domain/temperature";
import { aiModelsResource } from "./ai-models-store";
import { problemOf } from "./problem-description";

/** Задаёт температуру модели Leo; null возвращает встроенную (0). Экран перечитывается в любом случае. */
export async function setLeoTemperature(temperature: number | null) {
  try {
    await aiModelsApi.setTemperature("leo", temperature);
    toast.success(temperature === null ? "Температура Leo сброшена" : "Температура Leo сохранена", {
      description: "Все процессы перейдут на неё в течение минуты.",
    });
  } catch (error) {
    toast.error("Температура не сохранена", { description: problemOf(error) });
  } finally {
    await aiModelsResource.refresh();
  }
}

/** Значение поля после ввода: неверное — объясняется, не отличающееся от сохранённого — не отправляется. */
export function commitLeoTemperature(raw: string, stored: number | null) {
  const input = parseTemperature(raw);
  if (input.kind === "invalid") {
    toast.error("Температура не сохранена", {
      description: "Нужно число от 0 до 2.",
    });
    return;
  }
  const next = input.kind === "value" ? input.value : null;
  if (next !== stored) void setLeoTemperature(next);
}
