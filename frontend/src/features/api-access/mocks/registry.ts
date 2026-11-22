import type { ApiAccount } from "../domain/contract";
import { type AccountState, createSeed } from "./seed";

const states: Partial<Record<ApiAccount, AccountState>> = {};

/** Одно состояние примерного API на роль: ключи, журнал, вебхуки и Telegram переживают перерисовки. */
export function stateOf(account: ApiAccount): AccountState {
  states[account] ??= createSeed(account);
  return states[account];
}

/** Ответ примерного API с кодом ошибки в конверте бэкенда (ADR 0008). */
export class MockApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message = code,
  ) {
    super(message);
  }
}
