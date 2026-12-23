import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type { Me, Tokens } from "../domain/session";

const CSRF_HEADER = "X-CSRF-Token";

/** Новый токен доступа по refresh-cookie; CSRF-значение — из cookie этой же сессии, если она есть. */
export function refreshSession(csrf: string | null): Promise<Tokens> {
  const headers = csrf === null ? {} : { [CSRF_HEADER]: csrf };
  return dataOf(apiClient.POST("/v1/auth/refresh", { headers }));
}

/** Закончить сессию этого устройства на сервере. */
export async function endSession(csrf: string | null): Promise<void> {
  const headers = csrf === null ? {} : { [CSRF_HEADER]: csrf };
  await dataOf(apiClient.POST("/v1/auth/logout", { headers }));
}

/** Вошедший человек: профиль, согласия, роли оператора. */
export function readMe(): Promise<Me> {
  return dataOf(apiClient.GET("/v1/me"));
}
