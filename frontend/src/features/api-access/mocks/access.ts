import type { ApiAccount, ApiRequestLog, ApiScope } from "../domain/contract";
import { MockApiError, stateOf } from "./registry";
import type { StoredKey } from "./seed-keys";

interface Authorized {
  account: ApiAccount;
  key: StoredKey;
}

/** Находит ключ по секрету: перебор двух ролей повторяет проверку хеша на сервере. */
function keyBySecret(secret: string): Authorized | null {
  for (const account of ["supplier", "store"] as const) {
    const key = stateOf(account).keys.find((item) => item.secret === secret);
    if (key) return { account, key };
  }
  return null;
}

function requestsLastMinute(account: ApiAccount, keyId: string): number {
  const border = Date.now() - 60_000;
  return stateOf(account).logs.filter((log) => log.keyId === keyId && log.at >= border).length;
}

/** Авторизация внешнего вызова: bearer-ключ, активность, право и лимит запросов в минуту. */
export function authorize(request: Request, scope: ApiScope): Authorized {
  const header = request.headers.get("authorization") ?? "";
  if (!header.startsWith("Bearer ")) throw new MockApiError(401, "missing_api_key");
  const found = keyBySecret(header.slice(7).trim());
  if (!found) throw new MockApiError(401, "invalid_api_key");
  if (found.key.status !== "active") throw new MockApiError(403, "revoked_api_key");
  if (!found.key.scopes.includes(scope)) throw new MockApiError(403, "scope_denied");
  if (requestsLastMinute(found.account, found.key.id) >= found.key.rateLimitPerMinute)
    throw new MockApiError(429, "rate_limited");
  return found;
}

/** Каждый внешний вызов попадает в журнал: ключ, статус, длительность и id запроса для поддержки. */
export function recordRequest(
  account: ApiAccount,
  key: StoredKey | null,
  request: Request,
  status: number,
  durationMs: number,
  errorCode: string | null,
  requestId = `req_${crypto.randomUUID().replaceAll("-", "").slice(0, 12)}`,
): ApiRequestLog {
  const state = stateOf(account);
  const log: ApiRequestLog = {
    id: `log-${crypto.randomUUID()}`,
    at: Date.now(),
    method: request.method,
    path: new URL(request.url).pathname,
    status,
    durationMs,
    keyId: key?.id ?? null,
    keyName: key?.name ?? "Без ключа",
    ip: "203.0.113.42",
    errorCode,
    requestId,
  };
  state.logs = [log, ...state.logs].slice(0, 500);
  if (key) {
    key.lastUsedAt = log.at;
    key.requestCount += 1;
  }
  return log;
}

/** Ответ с ошибкой в том же конверте, что у настоящего API. */
export function errorResponse(error: MockApiError): Response {
  return Response.json({ error: { code: error.code } }, { status: error.status });
}
