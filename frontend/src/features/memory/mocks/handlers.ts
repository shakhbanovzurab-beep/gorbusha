import { type MockRoute, mockRoute } from "@/mocks/routing";

import { memoryDemo } from "./demo-memory";

type FactParams = { params: Promise<{ fact_id: string }> };

const notFound = () => Response.json({ error: { code: "memory_fact_not_found" } }, { status: 404 });

const settingsRoute = {
  GET: () => Response.json(memoryDemo.enabled()),
  async PATCH(request: Request) {
    const body = (await request.json()) as { enabled: boolean };
    return Response.json(memoryDemo.setEnabled(body.enabled));
  },
};

const listRoute = {
  GET(request: Request) {
    return Response.json(memoryDemo.list(new URL(request.url).searchParams));
  },
  DELETE() {
    memoryDemo.forgetAll();
    return new Response(null, { status: 204 });
  },
};

const factRoute = {
  async PATCH(request: Request, { params }: FactParams) {
    const body = (await request.json()) as { statement?: string | null; pinned?: boolean | null };
    const fact = memoryDemo.update((await params).fact_id, body);
    return fact ? Response.json(fact) : notFound();
  },
  async DELETE(_request: Request, { params }: FactParams) {
    memoryDemo.forget((await params).fact_id);
    return new Response(null, { status: 204 });
  },
};

const acceptRoute = {
  async POST(_request: Request, { params }: FactParams) {
    const fact = memoryDemo.accept((await params).fact_id);
    return fact ? Response.json(fact) : notFound();
  },
};

const restoreRoute = {
  async POST(_request: Request, { params }: FactParams) {
    const fact = memoryDemo.restore((await params).fact_id);
    return fact ? Response.json(fact) : notFound();
  },
};

const importedRoute = {
  POST() {
    memoryDemo.turnDownImported();
    return new Response(null, { status: 204 });
  },
};

const summaryRoute = {
  GET: () => Response.json(memoryDemo.summary()),
};

const refreshRoute = {
  POST: () => Response.json(memoryDemo.refreshSummary()),
};

const summaryMessagesRoute = {
  async POST(request: Request) {
    const body = (await request.json()) as { message?: string };
    return Response.json(memoryDemo.sendMessage(body.message ?? ""));
  },
};

export const handlers: MockRoute[] = [
  mockRoute("/v1/agent/memory/settings", settingsRoute, ["GET", "PATCH"]),
  mockRoute("/v1/agent/memory/summary", summaryRoute, ["GET"]),
  mockRoute("/v1/agent/memory/summary/refresh", refreshRoute, ["POST"]),
  mockRoute("/v1/agent/memory/summary/messages", summaryMessagesRoute, ["POST"]),
  mockRoute("/v1/agent/memory/imported/turn-down", importedRoute, ["POST"]),
  mockRoute("/v1/agent/memory", listRoute, ["GET", "DELETE"]),
  mockRoute("/v1/agent/memory/:fact_id", factRoute, ["PATCH", "DELETE"]),
  mockRoute("/v1/agent/memory/:fact_id/accept", acceptRoute, ["POST"]),
  mockRoute("/v1/agent/memory/:fact_id/restore", restoreRoute, ["POST"]),
];
