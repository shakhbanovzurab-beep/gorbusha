import {
  CURRENCIES,
  type Currency,
  type Plan,
  type PlanCapabilities,
  type PlanDraft,
  type Prices,
} from "./contract";
import { moneyInput, optionalIntInput, parseMoney, parseOptionalInt } from "./format";

/* The plan form keeps only the fields the operator edits: name, slug, price and limits.
 * The rest of the API's draft is preserved from the plan being edited, or filled with the
 * product defaults for a new plan. */

export type PriceInputs = Record<Currency, string>;
export type PricePeriod = "price_monthly" | "price_yearly";

export type PlanValues = {
  name: string;
  slug: string;
  price_monthly: PriceInputs;
  price_yearly: PriceInputs;
  meeting_minutes_per_month: string;
  file_manager_gb: string;
  knowledge_base_mb: string;
  room_participants: string;
};

export type PlanTextKey = { [K in keyof PlanValues]: PlanValues[K] extends string ? K : never }[keyof PlanValues];

const FREE: PriceInputs = { RUB: "0", USD: "0", EUR: "0" };
const NO_CAPABILITIES = Object.fromEntries(
  [
    "shared_workspace",
    "member_management",
    "centralized_billing",
    "sso",
    "admin_controls",
    "priority_support",
    "usage_analytics",
    "frontier_models",
  ].map((capability) => [capability, false]),
) as PlanCapabilities;

export const EMPTY_PLAN: PlanValues = {
  name: "",
  slug: "",
  price_monthly: FREE,
  price_yearly: FREE,
  meeting_minutes_per_month: "",
  file_manager_gb: "",
  knowledge_base_mb: "",
  room_participants: "",
};

const priceInputs = (prices: Prices) =>
  Object.fromEntries(CURRENCIES.map((c) => [c, moneyInput(prices[c])])) as PriceInputs;
const parsePrices = (inputs: PriceInputs) =>
  Object.fromEntries(CURRENCIES.map((c) => [c, parseMoney(inputs[c])])) as Prices;

export function planValuesOf(plan: Plan): PlanValues {
  return {
    name: plan.name,
    slug: plan.slug,
    price_monthly: priceInputs(plan.price_monthly),
    price_yearly: priceInputs(plan.price_yearly),
    meeting_minutes_per_month: optionalIntInput(plan.limits.meeting_minutes_per_month),
    file_manager_gb: optionalIntInput(plan.limits.file_manager_gb),
    knowledge_base_mb: optionalIntInput(plan.limits.knowledge_base_mb),
    room_participants: optionalIntInput(plan.limits.room_participants ?? null),
  };
}

/** The draft to validate; unparseable numbers become NaN so the schema reports them. */
export function planCandidateOf(values: PlanValues, plan: Plan | null): PlanDraft {
  return {
    ...(plan
      ? {
          description: plan.description,
          audience: plan.audience,
          seats: plan.seats,
          custom_pricing: false,
          capabilities: plan.capabilities,
          features: plan.features,
          is_active: plan.is_active,
          is_featured: plan.is_featured,
          sort_order: plan.sort_order,
        }
      : {
          description: "",
          audience: "individual" as const,
          seats: null,
          custom_pricing: false,
          capabilities: NO_CAPABILITIES,
          features: [],
          is_active: true,
          is_featured: false,
          sort_order: 0,
        }),
    name: values.name,
    slug: values.slug,
    price_monthly: parsePrices(values.price_monthly),
    price_yearly: parsePrices(values.price_yearly),
    limits: {
      meeting_minutes_per_month: parseOptionalInt(values.meeting_minutes_per_month),
      file_manager_gb: parseOptionalInt(values.file_manager_gb),
      knowledge_base_mb: parseOptionalInt(values.knowledge_base_mb),
      room_participants: parseOptionalInt(values.room_participants),
    },
  };
}

/** Error keys from validation paths: `limits.file_manager_gb` → `file_manager_gb`. */
export function planFieldKey(path: string) {
  if (path.startsWith("limits.")) return path.slice("limits.".length);
  return path;
}

export const planInputId = (key: string) => `plan-${key.replaceAll("_", "-").replaceAll(".", "-")}`;

/** How much cheaper a year is than 12 monthly payments, from the rouble prices. */
export function yearlyHint(values: PlanValues) {
  const monthly = parseMoney(values.price_monthly.RUB);
  const yearly = parseMoney(values.price_yearly.RUB);
  if (!(monthly > 0) || !(yearly > 0)) return "Укажите цену в месяц и в год во всех валютах.";
  const saving = Math.round((1 - yearly / (monthly * 12)) * 100);
  if (saving > 0) return `Год дешевле 12 месяцев на ${saving}% (по рублёвой цене).`;
  if (saving < 0) return "Годовая цена выше, чем 12 месяцев помесячной оплаты.";
  return "Без скидки за годовую оплату.";
}
