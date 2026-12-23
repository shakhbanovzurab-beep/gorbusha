/**
 * Причины, по которым вход не удался, — коды ответа бэкенда (identity, ADR 0008). Интерфейс превращает их
 * в слова; неизвестный код — общая ошибка с номером запроса.
 */
export const AUTH_PROBLEMS = [
  "invalid_credentials",
  "captcha_failed",
  "account_banned",
  "account_frozen",
  "account_disabled",
  "account_unavailable",
  "rate_limited",
  "invalid_email",
  "password_too_short",
  "password_too_long",
] as const;

export type AuthProblem = (typeof AUTH_PROBLEMS)[number] | "unknown";

export function authProblemOf(code: string | null | undefined): AuthProblem {
  return AUTH_PROBLEMS.find((problem) => problem === code) ?? "unknown";
}
