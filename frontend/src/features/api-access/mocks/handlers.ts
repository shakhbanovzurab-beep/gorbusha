import { type MockRoute, mockRoute } from "@/mocks/routing";

import type { ApiAccount, ApiKeyDraft, ApiLogsFilter, TelegramDraft, WebhookDraft } from "../domain/contract";
import { createKey, deleteKey, listKeys, revokeKey, updateKey } from "./keys";
import { logs } from "./logs";
import { handleOpen } from "./open";
import { overview } from "./overview";
import { runPlayground } from "./playground";
import { MockApiError } from "./registry";
import { connectTelegram, disconnectTelegram, pauseTelegram, telegram } from "./telegram";
import { createWebhook, deleteWebhook, deliveries, listWebhooks, testWebhook, updateWebhook } from "./webhooks";

const accountOf = (value: string): ApiAccount => {
  if (value === "supplier" || value === "store") return value;
  throw new MockApiError(404, "account_not_found");
};

const bodyOf = async <T>(request: Request): Promise<T> => (await request.json().catch(() => null)) as T;
const noContent = () => new Response(null, { status: 204 });

/** Ответ примерного API: конверт ошибки тот же, что у бэкенда. */
function respond(run: () => unknown | Promise<unknown>): Promise<Response> {
  return Promise.resolve()
    .then(run)
    .then((result) => (result instanceof Response ? result : Response.json(result ?? null)))
    .catch((error: unknown) => {
      if (error instanceof MockApiError)
        return Response.json({ error: { code: error.code } }, { status: error.status });
      throw error;
    });
}

const overviewRoute = {
  GET(_request: Request, { params }: { params: Promise<{ account: string }> }) {
    return respond(async () => overview(accountOf((await params).account)));
  },
};

const keysRoute = {
  GET(_request: Request, { params }: { params: Promise<{ account: string }> }) {
    return respond(async () => listKeys(accountOf((await params).account)));
  },
  POST(request: Request, { params }: { params: Promise<{ account: string }> }) {
    return respond(async () => createKey(accountOf((await params).account), await bodyOf<ApiKeyDraft>(request)));
  },
};

const keyRoute = {
  PATCH(request: Request, { params }: { params: Promise<{ account: string; id: string }> }) {
    return respond(async () => {
      const { account, id } = await params;
      return updateKey(accountOf(account), id, await bodyOf<Partial<ApiKeyDraft>>(request));
    });
  },
  DELETE(_request: Request, { params }: { params: Promise<{ account: string; id: string }> }) {
    return respond(async () => {
      const { account, id } = await params;
      deleteKey(accountOf(account), id);
      return noContent();
    });
  },
};

const revokeRoute = {
  POST(_request: Request, { params }: { params: Promise<{ account: string; id: string }> }) {
    return respond(async () => {
      const { account, id } = await params;
      return revokeKey(accountOf(account), id);
    });
  },
};

const logsRoute = {
  GET(request: Request, { params }: { params: Promise<{ account: string }> }) {
    return respond(async () => {
      const url = new URL(request.url);
      const filter: ApiLogsFilter = {
        keyId: url.searchParams.get("key_id"),
        status: (url.searchParams.get("status") ?? "all") as ApiLogsFilter["status"],
        search: url.searchParams.get("q") ?? "",
      };
      return logs(accountOf((await params).account), filter);
    });
  },
};

const webhooksRoute = {
  GET(_request: Request, { params }: { params: Promise<{ account: string }> }) {
    return respond(async () => listWebhooks(accountOf((await params).account)));
  },
  POST(request: Request, { params }: { params: Promise<{ account: string }> }) {
    return respond(async () => createWebhook(accountOf((await params).account), await bodyOf<WebhookDraft>(request)));
  },
};

const webhookRoute = {
  PATCH(request: Request, { params }: { params: Promise<{ account: string; id: string }> }) {
    return respond(async () => {
      const { account, id } = await params;
      return updateWebhook(accountOf(account), id, await bodyOf<{ enabled?: boolean; events?: string[] }>(request));
    });
  },
  DELETE(_request: Request, { params }: { params: Promise<{ account: string; id: string }> }) {
    return respond(async () => {
      const { account, id } = await params;
      deleteWebhook(accountOf(account), id);
      return noContent();
    });
  },
};

const webhookTestRoute = {
  POST(_request: Request, { params }: { params: Promise<{ account: string; id: string }> }) {
    return respond(async () => {
      const { account, id } = await params;
      return testWebhook(accountOf(account), id);
    });
  },
};

const deliveriesRoute = {
  GET(_request: Request, { params }: { params: Promise<{ account: string; id: string }> }) {
    return respond(async () => {
      const { account, id } = await params;
      return deliveries(accountOf(account), id);
    });
  },
};

const telegramRoute = {
  GET(_request: Request, { params }: { params: Promise<{ account: string }> }) {
    return respond(async () => telegram(accountOf((await params).account)));
  },
  PUT(request: Request, { params }: { params: Promise<{ account: string }> }) {
    return respond(async () =>
      connectTelegram(accountOf((await params).account), await bodyOf<TelegramDraft>(request)),
    );
  },
  PATCH(request: Request, { params }: { params: Promise<{ account: string }> }) {
    return respond(async () => {
      const { paused } = await bodyOf<{ paused: boolean }>(request);
      return pauseTelegram(accountOf((await params).account), paused === true);
    });
  },
  DELETE(_request: Request, { params }: { params: Promise<{ account: string }> }) {
    return respond(async () => disconnectTelegram(accountOf((await params).account)));
  },
};

const playgroundRoute = {
  POST(request: Request, { params }: { params: Promise<{ account: string }> }) {
    return respond(async () => {
      const { keyId, path } = await bodyOf<{ keyId: string; path: string }>(request);
      return runPlayground(accountOf((await params).account), keyId, path);
    });
  },
};

const openRoute = {
  GET: handleOpen,
  POST: handleOpen,
  PUT: handleOpen,
  PATCH: handleOpen,
};

export const handlers: MockRoute[] = [
  mockRoute("/api/api-access/:account/overview", overviewRoute, ["GET"]),
  mockRoute("/api/api-access/:account/keys", keysRoute, ["GET", "POST"]),
  mockRoute("/api/api-access/:account/keys/:id", keyRoute, ["PATCH", "DELETE"]),
  mockRoute("/api/api-access/:account/keys/:id/revoke", revokeRoute, ["POST"]),
  mockRoute("/api/api-access/:account/logs", logsRoute, ["GET"]),
  mockRoute("/api/api-access/:account/webhooks", webhooksRoute, ["GET", "POST"]),
  mockRoute("/api/api-access/:account/webhooks/:id", webhookRoute, ["PATCH", "DELETE"]),
  mockRoute("/api/api-access/:account/webhooks/:id/test", webhookTestRoute, ["POST"]),
  mockRoute("/api/api-access/:account/webhooks/:id/deliveries", deliveriesRoute, ["GET"]),
  mockRoute("/api/api-access/:account/telegram", telegramRoute, ["GET", "PUT", "PATCH", "DELETE"]),
  mockRoute("/api/api-access/:account/playground", playgroundRoute, ["POST"]),
  mockRoute("/v1/open/*", openRoute, ["GET", "POST", "PUT", "PATCH"]),
];
