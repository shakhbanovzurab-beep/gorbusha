import type { useTranslations } from "use-intl";

import type { Step } from "../model/registration-state";

export const STEPS = [
  { id: "company", number: 1 },
  { id: "details", number: 2 },
  { id: "code", number: 3 },
  { id: "payment", number: 4 },
] as const;

export const STEP_NUMBERS: Record<Step, number> = {
  company: 1,
  details: 2,
  code: 3,
  payment: 4,
  checking: 4,
};

export type Translate = ReturnType<typeof useTranslations<"identityRegister">>;

export function titleOf(step: Step, t: Translate): string {
  switch (step) {
    case "checking":
      return t("paid.title");
    case "payment":
      return t("payment.title");
    case "code":
      return t("code.title");
    case "details":
      return t("details.title");
    default:
      return t("company.title");
  }
}

export function descriptionOf(step: Step, t: Translate): string {
  return step === "details" ? t("details.hint") : "";
}

export function stepLabel(id: (typeof STEPS)[number]["id"], t: Translate): string {
  switch (id) {
    case "company":
      return t("steps.company");
    case "details":
      return t("steps.details");
    case "code":
      return t("steps.code");
    default:
      return t("steps.payment");
  }
}

export function railLine(done: boolean, current: boolean): string {
  if (current) return "bg-background";
  return done ? "bg-background/55" : "bg-background/15";
}

export function paymentLabel(pending: boolean, hasUrl: boolean, t: Translate): string {
  if (pending) return t("payment.paying");
  return hasUrl ? t("payment.continue") : t("payment.pay");
}
