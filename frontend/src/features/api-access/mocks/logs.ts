import type { ApiAccount, ApiLogsFilter, ApiLogsPage } from "../domain/contract";
import { stateOf } from "./registry";

/** Журнал с фильтрами ключа, статуса и поиска по пути; итоги считаются по всему журналу. */
export function logs(account: ApiAccount, filter: ApiLogsFilter): ApiLogsPage {
  const all = stateOf(account).logs;
  const needle = filter.search.trim().toLocaleLowerCase();
  const items = all.filter((log) => {
    if (filter.keyId && log.keyId !== filter.keyId) return false;
    if (filter.status === "success" && log.status >= 400) return false;
    if (filter.status === "error" && log.status < 400) return false;
    if (needle && !`${log.method} ${log.path} ${log.keyName}`.toLocaleLowerCase().includes(needle)) return false;
    return true;
  });
  return {
    items: items.slice(0, 100),
    totals: { requests: all.length, errors: all.filter((log) => log.status >= 400).length },
  };
}
