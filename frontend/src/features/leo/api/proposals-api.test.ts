import { describe, expect, it, vi } from "vitest";

import type { LeoProposal } from "../domain/proposals";

/* Карточку оператора платформы решают его маршруты в админке, карточку человека — его (ADR 0098 LO-D6). */

const client = vi.hoisted(() => ({
  apiClient: {
    GET: vi.fn(),
    POST: vi.fn(async () => ({ data: {}, response: new Response() })),
  },
}));
vi.mock("@/lib/api/app-client", () => client);

const { proposalsApi } = await import("./proposals-api");

const proposal = (operator: boolean): LeoProposal => ({
  id: "a1",
  tool: "admin.block_account",
  title: "Заблокировать аккаунт",
  space: "Платформа",
  origin: { kind: "thread", app: null },
  reversibility: "compensable",
  warning: false,
  taint: null,
  operator,
  preview: { kind: "fields", fields: [], body: null },
  status: "proposed",
  outcome: null,
  nonce: "n",
  created_at: "2026-12-15T10:00:00Z",
  expires_at: "2026-12-15T11:00:00Z",
  resolved_at: null,
});

describe("proposalsApi", () => {
  it("decides the operator's card under the admin's routes and a person's under theirs", async () => {
    await proposalsApi.approve(proposal(true));
    await proposalsApi.reject(proposal(true));
    await proposalsApi.approve(proposal(false));

    expect(client.apiClient.POST.mock.calls.map((call: unknown[]) => call[0])).toEqual([
      "/v1/admin/agent/actions/{action_id}/approve",
      "/v1/admin/agent/actions/{action_id}/reject",
      "/v1/agent/actions/{action_id}/approve",
    ]);
  });
});
