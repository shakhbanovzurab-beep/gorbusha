import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import type { AppearancePatch, StoredAppearance } from "../domain/appearance";

// Settings › Appearance — маршруты identity (`/v1/me/appearance`): одни настройки на обе панели и все устройства.

type AppearanceOut = components["schemas"]["AppearanceOut"];

function storedOf({ revision, updated_at: _updatedAt, ...appearance }: AppearanceOut): StoredAppearance {
  return { appearance, revision };
}

export const appearanceApi = {
  get: (): Promise<StoredAppearance> => dataOf(apiClient.GET("/v1/me/appearance")).then(storedOf),
  patch: (patch: AppearancePatch): Promise<StoredAppearance> =>
    dataOf(apiClient.PATCH("/v1/me/appearance", { body: patch })).then(storedOf),
  restoreDefaults: (): Promise<StoredAppearance> => dataOf(apiClient.DELETE("/v1/me/appearance")).then(storedOf),
};
