/** Коды чтения Leo из API — строки; здесь они сужаются до известных значений с запасным вариантом. */

const pick =
  <T extends string>(known: readonly T[], fallback: T) =>
  (value: string | null | undefined): T =>
    known.includes(value as T) ? (value as T) : fallback;

export const triageOf = pick(["needs_you", "fyi", "low"] as const, "fyi");
export const urgencyOf = pick(["high", "medium", "low"] as const, "low");
export const ruleOf = pick(
  [
    "rule_outgoing",
    "rule_bulk",
    "rule_sender_dismissed",
    "rule_copied",
    "rule_answered",
    "rule_known_correspondent",
    "rule_direct",
  ] as const,
  "rule_direct",
);
export const limitOf = pick(
  [
    "consent_required",
    "model_role_unconfigured",
    "token_limit",
    "model_failed",
    "daily_cap",
    "answer_truncated",
    "invalid_answer",
    "unknown",
  ] as const,
  "unknown",
);
export const factOf = pick(["date", "amount", "deadline", "condition", "contact", "document"] as const, "condition");
