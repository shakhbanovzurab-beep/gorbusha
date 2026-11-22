import type { ApiAccount, ApiKey, ApiKeyDraft, CreatedApiKey } from "../domain/contract";
import { scopesFor } from "../domain/scopes";
import { MockApiError, stateOf } from "./registry";
import type { StoredKey } from "./seed-keys";

const DAY = 86_400_000;

const publicKey = (stored: StoredKey): ApiKey => {
  const { secret: _secret, ...rest } = stored;
  return { ...rest, scopes: [...rest.scopes] };
};

const secretFor = (account: ApiAccount, environment: "live" | "test") =>
  `sk_${environment}_${account === "supplier" ? "sup" : "store"}_${crypto.randomUUID().replaceAll("-", "").slice(0, 16)}`;

export const listKeys = (account: ApiAccount): ApiKey[] => stateOf(account).keys.map(publicKey);

export function createKey(account: ApiAccount, draft: ApiKeyDraft): CreatedApiKey {
  const name = draft.name.trim();
  if (!name) throw new MockApiError(422, "api_key_name_required");
  const allowed = new Set(scopesFor(account).map((item) => item.scope));
  const scopes = draft.scopes.filter((scope) => allowed.has(scope));
  if (scopes.length === 0) throw new MockApiError(422, "api_key_scopes_required");
  const secret = secretFor(account, draft.environment);
  const stored: StoredKey = {
    id: `key-${crypto.randomUUID()}`,
    name,
    secret,
    prefix: `${secret.slice(0, 15)}…`,
    environment: draft.environment,
    scopes,
    status: "active",
    createdAt: Date.now(),
    lastUsedAt: null,
    expiresAt: draft.expiresInDays === null ? null : Date.now() + draft.expiresInDays * DAY,
    rateLimitPerMinute: draft.rateLimitPerMinute,
    requestCount: 0,
  };
  stateOf(account).keys.unshift(stored);
  return { ...publicKey(stored), secret };
}

export function updateKey(account: ApiAccount, id: string, draft: Partial<ApiKeyDraft>): ApiKey {
  const key = stateOf(account).keys.find((item) => item.id === id);
  if (!key) throw new MockApiError(404, "api_key_not_found");
  if (key.status !== "active") throw new MockApiError(409, "api_key_not_active");
  if (draft.name !== undefined) {
    const name = draft.name.trim();
    if (!name) throw new MockApiError(422, "api_key_name_required");
    key.name = name;
  }
  if (draft.scopes !== undefined) {
    const allowed = new Set(scopesFor(account).map((item) => item.scope));
    const scopes = draft.scopes.filter((scope) => allowed.has(scope));
    if (scopes.length === 0) throw new MockApiError(422, "api_key_scopes_required");
    key.scopes = scopes;
  }
  if (draft.rateLimitPerMinute !== undefined) key.rateLimitPerMinute = draft.rateLimitPerMinute;
  if (draft.expiresInDays !== undefined)
    key.expiresAt = draft.expiresInDays === null ? null : Date.now() + draft.expiresInDays * DAY;
  return publicKey(key);
}

export function revokeKey(account: ApiAccount, id: string): ApiKey {
  const key = stateOf(account).keys.find((item) => item.id === id);
  if (!key) throw new MockApiError(404, "api_key_not_found");
  key.status = "revoked";
  return publicKey(key);
}

export function deleteKey(account: ApiAccount, id: string): void {
  const state = stateOf(account);
  if (!state.keys.some((item) => item.id === id)) throw new MockApiError(404, "api_key_not_found");
  state.keys = state.keys.filter((item) => item.id !== id);
}
