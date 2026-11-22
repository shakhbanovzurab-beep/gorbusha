import { type MockRoute, mockRoute } from "@/mocks/routing";

import type { ModelRole, Tier } from "../domain/contract";
import { addModel, decideTier, demoAiModels, providerCheck, retireModel, setDefault, switchModel } from "./demo-models";

type ModelParams = { params: Promise<{ model_id: string }> };
type RoleParams = { params: Promise<{ role: ModelRole }> };

const notFound = () => Response.json({ error: { code: "model_not_found" } }, { status: 404 });

const listRoute = {
  GET: () => Response.json(demoAiModels()),
  async POST(request: Request) {
    const body = (await request.json()) as { openrouter_id: string; tier?: Tier | null };
    return Response.json(addModel(body.openrouter_id, body.tier ?? null), { status: 201 });
  },
};

const modelRoute = {
  async PATCH(request: Request, { params }: ModelParams) {
    const body = (await request.json()) as { enabled: boolean };
    const saved = switchModel((await params).model_id, body.enabled);
    return saved ? Response.json(saved) : notFound();
  },
  async DELETE(_request: Request, { params }: ModelParams) {
    return retireModel((await params).model_id) ? new Response(null, { status: 204 }) : notFound();
  },
};

const tierRoute = {
  async POST(request: Request, { params }: ModelParams) {
    const body = (await request.json()) as { decision: "confirm" | "decline" };
    const saved = decideTier((await params).model_id, body.decision);
    return saved ? Response.json(saved) : notFound();
  },
};

const defaultsRoute = {
  async PUT(request: Request, { params }: RoleParams) {
    const body = (await request.json()) as { model_id: string; fallback_model_id?: string | null };
    return Response.json(setDefault((await params).role, body.model_id, body.fallback_model_id ?? null));
  },
};

const checkRoute = {
  POST: () => Response.json(providerCheck()),
};

export const handlers: MockRoute[] = [
  mockRoute("/v1/admin/ai-models", listRoute, ["GET", "POST"]),
  mockRoute("/v1/admin/ai-models/check", checkRoute, ["POST"]),
  mockRoute("/v1/admin/ai-models/:model_id", modelRoute, ["PATCH", "DELETE"]),
  mockRoute("/v1/admin/ai-models/:model_id/tier", tierRoute, ["POST"]),
  mockRoute("/v1/admin/ai-models/defaults/:role", defaultsRoute, ["PUT"]),
];
