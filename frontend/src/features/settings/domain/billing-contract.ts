/* Billing and usage part of the settings API contract (see settings-contract.ts). */

/*
 * ---------- Usage: GET /v1/settings/usage (billing, step 6), POST /v1/settings/usage/top-up ----------
 * Чтение — на бэкенде, `billing-contract.test.ts` держит `Usage` равным схеме; покупка пакета
 * ждёт платёжного провайдера и отвечает `payments_unavailable`.
 */

/**
 * Standard models only have a weekly allowance. Frontier models (the expensive ones — Claude Opus,
 * GPT Astra and the like) have one too, and extra tokens can be bought for them; nothing else can.
 */
export type ModelTier = "standard" | "frontier";

/** Tokens included in the plan for one tier this week; `limit_tokens` is null on a plan without a limit. */
export type WeeklyLimit = { tier: ModelTier; used_tokens: number; limit_tokens: number | null };

export type FrontierModelUsage = { model_id: string; provider: string; name: string; used_tokens: number };

/** A one-off bundle of extra frontier tokens. Purchased tokens don't reset weekly. */
export type TokenPack = { id: string; tokens: number; price_cents: number; currency: string };

export type Usage = {
  week_start: string;
  /** When the weekly allowances reset. */
  resets_at: string;
  limits: WeeklyLimit[];
  frontier: {
    /** Purchased tokens left; spent only after this week's frontier allowance runs out. */
    extra_tokens: number;
    /** This week, most used first. */
    models: FrontierModelUsage[];
    packs: TokenPack[];
  };
};

/** Returns the payment provider's checkout page for the pack. */
export type TopUpRequest = { pack_id: string };
export type TopUpResponse = { url: string };
