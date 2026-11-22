import type { AiModel, AiModelsResponse, ModelRole, RoleDefault, Tier } from "../domain/contract";

const DAY = 86_400_000;
const today = new Date();
const dateOf = (offset: number) => new Date(today.getTime() - offset * DAY).toISOString().slice(0, 10);

const model = (
  id: string,
  name: string,
  provider: string,
  capabilities: AiModel["capabilities"],
  priceIn: number,
  priceOut: number,
  spend: number,
  requests: number,
  enabled = true,
  tier: Tier = "standard",
): AiModel => ({
  id,
  openrouter_id: `${provider.toLocaleLowerCase()}/${id}`,
  name,
  provider,
  context_length: 128_000,
  max_output_tokens: 16_384,
  capabilities,
  price_input_per_m: priceIn,
  price_output_per_m: priceOut,
  month_spend: spend,
  month_requests: requests,
  enabled,
  is_default: id === "gpt-4o-mini",
  tier,
  tier_proposed: null,
});

let models: AiModel[] = [
  model("gpt-4o-mini", "GPT-4o mini", "OpenAI", ["text", "vision"], 0.15, 0.6, 42.1, 18_420),
  model("gpt-4o", "GPT-4o", "OpenAI", ["text", "vision"], 2.5, 10, 38.7, 5_210),
  model("claude-3.5-sonnet", "Claude 3.5 Sonnet", "Anthropic", ["text", "vision"], 3, 15, 31.2, 3_900),
  model("gemini-2.0-flash", "Gemini 2.0 Flash", "Google", ["text", "vision"], 0.1, 0.4, 9.4, 6_700),
  model("deepseek-chat", "DeepSeek Chat", "DeepSeek", ["text"], 0.27, 1.1, 4.8, 2_100),
  model("o3-mini", "o3-mini", "OpenAI", ["text"], 1.1, 4.4, 12.5, 1_500, true, "frontier"),
];

let defaults: RoleDefault[] = [
  { role: "leo", model_id: "gpt-4o-mini", fallback_model_id: "claude-3.5-sonnet" },
  { role: "live_answers", model_id: "gemini-2.0-flash", fallback_model_id: "gpt-4o-mini" },
  { role: "screenshots", model_id: "gpt-4o", fallback_model_id: "claude-3.5-sonnet" },
  { role: "code", model_id: "claude-3.5-sonnet", fallback_model_id: "deepseek-chat" },
  { role: "system_design", model_id: "gpt-4o", fallback_model_id: null },
  { role: "notes", model_id: "gpt-4o-mini", fallback_model_id: "gemini-2.0-flash" },
];

const daily = Array.from({ length: 14 }, (_, index) => ({
  date: dateOf(13 - index),
  cost: Math.round((2.4 + Math.sin(index / 2) * 1.2 + index * 0.13) * 100) / 100,
}));

const provider = {
  provider: "openrouter" as const,
  key_configured: true,
  key_hint: "sk-or-v1-…7f2a",
  credits: { total: 500, used: 371.6, remaining: 128.4 },
  source: "backend" as const,
  sync_error: null,
};

export function demoAiModels(): AiModelsResponse {
  return {
    provider,
    spend: {
      today: daily.at(-1)?.cost ?? 0,
      month: 128.4,
      forecast_month: 260.1,
      tokens_in_month: 18_420_000,
      tokens_out_month: 3_120_000,
      requests_month: 42_100,
      outside_catalogue: { spend: 3.2, requests: 410 },
      daily,
    },
    models,
    defaults,
  };
}

export function switchModel(id: string, enabled: boolean): AiModel | null {
  const found = models.find((item) => item.id === id);
  if (!found) return null;
  models = models.map((item) => (item.id === id ? { ...item, enabled } : item));
  return models.find((item) => item.id === id) ?? null;
}

export function addModel(openrouterId: string, tier: Tier | null): AiModel {
  const existing = models.find((item) => item.openrouter_id === openrouterId);
  if (existing) return existing;
  const id = openrouterId.split("/").at(-1) ?? openrouterId;
  const added = model(
    id,
    id,
    openrouterId.split("/")[0] ?? "OpenRouter",
    ["text"],
    0,
    0,
    0,
    0,
    false,
    tier ?? "standard",
  );
  added.openrouter_id = openrouterId;
  models = [...models, added];
  return added;
}

export function retireModel(id: string): boolean {
  const before = models.length;
  models = models.filter((item) => item.id !== id);
  return models.length < before;
}

export function decideTier(id: string, decision: "confirm" | "decline"): AiModel | null {
  const found = models.find((item) => item.id === id);
  if (!found) return null;
  models = models.map((item) =>
    item.id === id
      ? { ...item, tier: decision === "confirm" ? (item.tier_proposed ?? item.tier) : item.tier, tier_proposed: null }
      : item,
  );
  return models.find((item) => item.id === id) ?? null;
}

export function setDefault(role: ModelRole, modelId: string, fallbackId: string | null): RoleDefault {
  const chosen: RoleDefault = { role, model_id: modelId, fallback_model_id: fallbackId };
  defaults = [...defaults.filter((item) => item.role !== role), chosen];
  models = models.map((item) => ({ ...item, is_default: role === "leo" ? item.id === modelId : item.is_default }));
  return chosen;
}

export const providerCheck = () => ({
  ok: true,
  latency_ms: 118,
  code: null,
  checked_at: new Date().toISOString(),
  provider,
});
