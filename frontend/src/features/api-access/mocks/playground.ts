import type { ApiAccount, PlaygroundResult } from "../domain/contract";
import { recordRequest } from "./access";
import { readOpen, scopeFor } from "./open";
import { MockApiError, stateOf } from "./registry";

/** Пробный GET из документации: проходит те же проверки ключа и права, что и внешний вызов. */
export function runPlayground(account: ApiAccount, keyId: string, path: string): PlaygroundResult {
  const key = stateOf(account).keys.find((item) => item.id === keyId);
  if (!key) throw new MockApiError(404, "api_key_not_found");
  if (key.status !== "active") throw new MockApiError(403, "revoked_api_key");
  const scope = scopeFor("GET", path);
  if (!scope) throw new MockApiError(404, "not_found");
  if (!key.scopes.includes(scope)) throw new MockApiError(403, "scope_denied");

  const started = performance.now();
  const request = new Request(`https://api.shosai.tech${path}`, {
    method: "GET",
    headers: { authorization: `Bearer ${key.secret}` },
  });
  const body = readOpen(account, path, undefined, new URL(request.url));
  const durationMs = 28 + Math.round(Math.random() * 90);
  const log = recordRequest(account, key, request, 200, durationMs, null);
  return { status: 200, durationMs: Math.round(performance.now() - started), requestId: log.requestId, body };
}
