import type { ApiAccount, ApiOverview } from "../domain/contract";
import { stateOf } from "./registry";

const HOUR = 3_600_000;

/** Сводка для шапки раздела: активные ключи, запросы и ошибки за сутки, вебхуки и Telegram. */
export function overview(account: ApiAccount): ApiOverview {
  const state = stateOf(account);
  const border = Date.now() - 24 * HOUR;
  const today = state.logs.filter((log) => log.at >= border);
  const hourly = Array.from({ length: 24 }, (_, index) => {
    const from = Date.now() - (24 - index) * HOUR;
    return state.logs.filter((log) => log.at >= from && log.at < from + HOUR).length;
  });
  return {
    activeKeys: state.keys.filter((key) => key.status === "active").length,
    requests24h: today.length,
    errors24h: today.filter((log) => log.status >= 400).length,
    webhookEndpoints: state.webhooks.filter((hook) => hook.enabled).length,
    telegramConnected: state.telegram.status !== "disconnected",
    lastRequestAt: state.logs[0]?.at ?? null,
    hourly,
  };
}
