"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { aiModelsApi } from "../api/ai-models-api";
import type { PickerSource } from "../domain/contract";
import { problemOf } from "./problem-description";

const KEY = ["admin", "decisions", "model"] as const;

/** Модели OpenRouter для решений: только закреплённые версии, псевдонимы сервер не отдаёт. */
export const decisionSource: PickerSource = {
  key: ["admin", "decisions", "models"],
  load: aiModelsApi.decisionModels,
};

/** Модель, по которой сейчас решает Leo, и её статус нулевого хранения. */
export function useDecisionModel() {
  return useQuery({ queryKey: KEY, queryFn: aiModelsApi.decisionModel });
}

/** Смена модели решений: сервер примет её, только если все её эндпоинты не хранят данные. */
export function useChooseDecisionModel() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: aiModelsApi.chooseDecisionModel,
    onSuccess: (state) => {
      client.setQueryData(KEY, state);
      toast.success("Модель решений сменена", { description: "Все процессы перейдут на неё в течение 30 секунд." });
    },
    onError: (error: unknown) => toast.error("Модель решений не сменена", { description: problemOf(error) }),
  });
}
