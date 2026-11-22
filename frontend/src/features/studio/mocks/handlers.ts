import { type MockRoute, mockRoute } from "@/mocks/routing";

const models = [
  {
    id: "openai/gpt-4o-mini",
    provider: "OpenAI",
    name: "GPT-4o mini",
    tier: "standard",
    capabilities: ["text", "vision"],
    supports_temperature: true,
    supports_reasoning: false,
    max_output_tokens: 16_384,
  },
  {
    id: "openai/gpt-4o",
    provider: "OpenAI",
    name: "GPT-4o",
    tier: "standard",
    capabilities: ["text", "vision"],
    supports_temperature: true,
    supports_reasoning: false,
    max_output_tokens: 16_384,
  },
  {
    id: "anthropic/claude-3.5-sonnet",
    provider: "Anthropic",
    name: "Claude 3.5 Sonnet",
    tier: "standard",
    capabilities: ["text", "vision"],
    supports_temperature: true,
    supports_reasoning: false,
    max_output_tokens: 8_192,
  },
  {
    id: "google/gemini-2.0-flash",
    provider: "Google",
    name: "Gemini 2.0 Flash",
    tier: "standard",
    capabilities: ["text", "vision"],
    supports_temperature: true,
    supports_reasoning: false,
    max_output_tokens: 8_192,
  },
];

const modelsRoute = {
  GET: () => Response.json({ models, roles: [] }),
};

const roleRoute = {
  async PUT(request: Request, { params }: { params: Promise<{ role: string }> }) {
    await request.json();
    return Response.json({ role: (await params).role, model_id: null });
  },
};

export const handlers: MockRoute[] = [
  mockRoute("/v1/studio/models", modelsRoute, ["GET"]),
  mockRoute("/v1/studio/models/roles/:role", roleRoute, ["PUT"]),
];
