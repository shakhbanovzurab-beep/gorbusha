import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type {
  AiModel,
  AiModelsResponse,
  ConnectionCheckResponse,
  DecisionModel,
  ModelRole,
  OpenRouterModel,
  OpenRouterOutput,
  PickerModel,
  ProviderStatus,
  RoleDefault,
  Tier,
} from "../domain/contract";

const model = (id: string) => ({ params: { path: { model_id: id } } });

/** Экран AI-моделей на API studio (`/v1/admin/ai-models*`, сессия администратора). */
export const aiModelsApi = {
  list: (): Promise<AiModelsResponse> => dataOf(apiClient.GET("/v1/admin/ai-models")),
  add: (openrouterId: string, tier: Tier | null): Promise<AiModel> =>
    dataOf(apiClient.POST("/v1/admin/ai-models", { body: { openrouter_id: openrouterId, tier } })),
  switch: (id: string, enabled: boolean): Promise<AiModel> =>
    dataOf(apiClient.PATCH("/v1/admin/ai-models/{model_id}", { ...model(id), body: { enabled } })),
  setDefault: (role: ModelRole, modelId: string, fallbackId: string | null): Promise<RoleDefault> =>
    dataOf(
      apiClient.PUT("/v1/admin/ai-models/defaults/{role}", {
        params: { path: { role } },
        body: { model_id: modelId, fallback_model_id: fallbackId },
      }),
    ),
  setTemperature: (role: ModelRole, temperature: number | null): Promise<RoleDefault> =>
    dataOf(
      apiClient.PUT("/v1/admin/ai-models/defaults/{role}/temperature", {
        params: { path: { role } },
        body: { temperature },
      }),
    ),
  openrouter: (output: OpenRouterOutput): Promise<OpenRouterModel[]> =>
    dataOf(apiClient.GET("/v1/admin/ai-models/openrouter", { params: { query: { output } } })),
  decisionModel: (): Promise<DecisionModel> => dataOf(apiClient.GET("/v1/admin/decisions/model")),
  decisionModels: (): Promise<PickerModel[]> => dataOf(apiClient.GET("/v1/admin/decisions/models")),
  chooseDecisionModel: (model: string): Promise<DecisionModel> =>
    dataOf(apiClient.PUT("/v1/admin/decisions/model", { body: { model } })),
  check: (): Promise<ConnectionCheckResponse> => dataOf(apiClient.POST("/v1/admin/ai-models/check")),
  connectProvider: (apiKey: string): Promise<ProviderStatus> =>
    dataOf(apiClient.PUT("/v1/admin/ai-models/provider", { body: { api_key: apiKey } })),
};
