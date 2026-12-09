/**
 * Admin › Plans, from `/v1/admin/plans`.
 * snake_case to match Pydantic; errors are the platform's envelope. Money is in minor units
 * (kopecks, cents) per currency; dates are calendar days, `YYYY-MM-DD`, inclusive.
 */

/* ---------- Currencies ---------- */

/** Plans are sold in these currencies; every plan has a price in each. */
export const CURRENCIES = ["RUB", "USD", "EUR"] as const;
export type Currency = (typeof CURRENCIES)[number];
/** An amount in minor units per currency, e.g. `{ RUB: 99000, USD: 1200, EUR: 1100 }`. */
export type Prices = Record<Currency, number>;
export const CURRENCY_SYMBOL: Record<Currency, string> = { RUB: "₽", USD: "$", EUR: "€" };
export const CURRENCY_NAME: Record<Currency, string> = { RUB: "Рубли", USD: "Доллары", EUR: "Евро" };

/* ---------- Plans: GET/POST /admin/plans, PATCH/DELETE /admin/plans/{id} ---------- */

/**
 * What a plan includes. For a limit, `null` means "no limit" and `0` means the feature isn't included.
 * Once a plan's meeting minutes are used up, meetings stop until the next calendar month.
 */
export type PlanLimits = {
  meeting_minutes_per_month: number | null;
  /** File Manager storage, in GB. */
  file_manager_gb: number | null;
  /** Knowledge base storage, in MB (1024 MB is shown as 1 GB). */
  knowledge_base_mb: number | null;
  /** People in one video call, 2–1000; `null` takes the platform's ceiling (50). */
  room_participants?: number | null;
  /** Leo's standard-model tokens a week; `null` is unlimited, absent keeps the plan's value. */
  weekly_standard_tokens?: number | null;
  /** Leo's frontier-model tokens a week; `null` is unlimited, 0 is not included. */
  weekly_frontier_tokens?: number | null;
  /** The standard model's tokens a day; `null` is unlimited. */
  daily_standard_tokens?: number | null;
};

/** Which tab of the pricing page the plan is on. */
export type PlanAudience = "individual" | "team" | "enterprise";

/** How many users a plan is for. When set, the price is per user per period. */
export type PlanSeats = { min: number; max: number | null };

/** Team and enterprise extras a plan may switch on. */
export type PlanCapability =
  | "shared_workspace"
  | "member_management"
  | "centralized_billing"
  | "sso"
  | "admin_controls"
  | "priority_support"
  | "usage_analytics"
  | "frontier_models";
export type PlanCapabilities = Record<PlanCapability, boolean>;

export type Plan = {
  id: string;
  name: string;
  /** Unique, `a-z0-9-`; used in checkout links and by the desktop apps. */
  slug: string;
  description: string;
  audience: PlanAudience;
  /** null for a single-user plan. */
  seats: PlanSeats | null;
  /**
   * The price is agreed with sales: the pricing page shows "Custom" and a sales form instead of
   * checkout, and both price fields are zero.
   */
  custom_pricing: boolean;
  /** Per month when billed monthly, in every currency; all zero for a free plan. */
  price_monthly: Prices;
  /** Per year when billed yearly, in every currency. */
  price_yearly: Prices;
  limits: PlanLimits;
  capabilities: PlanCapabilities;
  /** Extra lines for the pricing card, shown before the limits ("Everything in Basic"). */
  features: string[];
  /** Offered to new customers. */
  is_active: boolean;
  /** Highlighted on the pricing page. */
  is_featured: boolean;
  /** Ascending order on the pricing page. */
  sort_order: number;
  /** Current paying or free subscribers; read-only. */
  subscribers: number;
  /** Archived plans keep their subscribers but can't be bought or edited until restored. */
  archived: boolean;
  created_at: string;
  updated_at: string;
};

export type PlanDraft = Omit<Plan, "id" | "subscribers" | "archived" | "created_at" | "updated_at">;
/** Any subset of the draft; `archived: false` restores an archived plan. */
export type PlanPatch = Partial<PlanDraft> & { archived?: boolean };

export type PlansResponse = { plans: Plan[] };

/** DELETE removes a plan without subscribers and archives one with subscribers. */
export type PlanDeleteResponse = {
  result: "deleted" | "archived";
  plan: Plan | null;
};

/* ---------- Limits shared by forms and validation ---------- */

export const PLAN_NAME_MAX = 60;
/** 10 000 000 major units (₽, $, €) in minor units. */
export const PRICE_MAX = 1_000_000_000;
