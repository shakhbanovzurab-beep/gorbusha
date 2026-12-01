import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import { apiRequest } from "@/lib/api/request";

import type { PortalRole } from "../domain/portal-role";
import type { Tokens } from "../domain/session";

/** Роль, которую сервер назначил человеку, и интерфейс, куда его вести. */
export interface PortalAccess {
  role: PortalRole;
  roles: PortalRole[];
  home: string;
}

/** Вход по почте и паролю: настоящий сервер ставит refresh-cookie, примерный — помнит аккаунт. */
export function signInWithPassword(email: string, password: string): Promise<Tokens> {
  return dataOf(
    apiClient.POST("/v1/auth/login", {
      body: { email, password, captcha_token: null },
    }),
  );
}

/**
 * Роль текущего человека. Отдельный маршрут экосистемы: у Gorbusha роль оператора не несёт смысла поставщика
 * или магазина, поэтому кабинет спрашивает её явно.
 */
export function readPortalAccess(token: string): Promise<PortalAccess> {
  return apiRequest<PortalAccess>("/v1/access/role", {
    headers: { authorization: `Bearer ${token}` },
  });
}

/** Письмо со ссылкой на новый пароль; ответ одинаковый, есть ли аккаунт. */
export async function requestPasswordReset(email: string): Promise<void> {
  await dataOf(
    apiClient.POST("/v1/auth/password/forgot", {
      body: { email, captcha_token: null },
    }),
  );
}

/** Только для разработки: ссылка, которую показало бы письмо. */
export function demoResetToken(email: string): Promise<{ token: string }> {
  return apiRequest<{ token: string }>(`/v1/access/demo-reset?email=${encodeURIComponent(email)}`);
}
