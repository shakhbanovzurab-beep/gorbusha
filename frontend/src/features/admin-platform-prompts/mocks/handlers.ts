import { type MockRoute, mockRoute } from "@/mocks/routing";

import type { DraftPatch } from "../domain/contract";
import { demoPrompts } from "./demo-prompts";

type VersionParams = { params: Promise<{ version_id: string }> };

const refused = (code: string, status: number) =>
  Response.json({ error: { code, request_id: "mock-request" }, detail: code }, { status });

const promptsRoute = {
  GET: () => Response.json(demoPrompts.get()),
};

const draftRoute = {
  async PATCH(request: Request) {
    return Response.json(demoPrompts.saveDraft((await request.json()) as DraftPatch));
  },
};

const publishRoute = {
  async POST(request: Request) {
    const body = (await request.json()) as { comment?: string };
    const next = demoPrompts.publish(body.comment ?? "");
    return next ? Response.json(next) : refused("nothing_to_publish", 409);
  },
};

const versionsRoute = {
  GET: () => Response.json(demoPrompts.versions()),
};

const versionRoute = {
  async GET(_request: Request, { params }: VersionParams) {
    const version = demoPrompts.version((await params).version_id);
    return version ? Response.json(version) : refused("version_not_found", 404);
  },
};

const restoreRoute = {
  async POST(request: Request, { params }: VersionParams) {
    const body = (await request.json()) as { comment?: string };
    const next = demoPrompts.restore((await params).version_id, body.comment ?? "");
    return next ? Response.json(next) : refused("version_not_found", 404);
  },
};

export const handlers: MockRoute[] = [
  mockRoute("/v1/admin/platform-prompts", promptsRoute, ["GET"]),
  mockRoute("/v1/admin/platform-prompts/draft", draftRoute, ["PATCH"]),
  mockRoute("/v1/admin/platform-prompts/publish", publishRoute, ["POST"]),
  mockRoute("/v1/admin/platform-prompts/versions", versionsRoute, ["GET"]),
  mockRoute("/v1/admin/platform-prompts/versions/:version_id", versionRoute, ["GET"]),
  mockRoute("/v1/admin/platform-prompts/versions/:version_id/restore", restoreRoute, ["POST"]),
];
