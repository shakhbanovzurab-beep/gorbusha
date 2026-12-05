import { useState, useTransition } from "react";

import { useTranslations } from "use-intl";

import { useRouter, useSearchParams } from "@/lib/navigation";

import type { Refusal } from "./outcome";
import type { CompanyLookupAnswer } from "./registration-requests";
import { type Details, type Kind, START, type Step } from "./registration-state";
import { turnstileSiteKey } from "./turnstile-host";
import { useRegistrationActions } from "./use-registration-actions";
import { useRegistrationEffects } from "./use-registration-effects";

/** The registration wizard's state and commands: role, INN, contacts, email code, payment. */
export function useRegistrationFlow() {
  const t = useTranslations("identityRegister");
  const router = useRouter();
  const params = useSearchParams();
  const paid = params.get("paid");
  const accountFromLink = params.get("account_id");
  const siteKey = turnstileSiteKey();
  // A return from the payment provider carries the step in the address; no effect has to replay it.
  const initialStep: Step = paid === "1" ? "checking" : paid === "0" ? "payment" : "company";
  const [step, setStep] = useState<Step>(initialStep);
  const [kind, setKind] = useState<Kind | null>("store");
  const [company, setCompany] = useState<CompanyLookupAnswer | null>(null);
  const [inn, setInn] = useState("");
  const [details, setDetails] = useState<Details>(START);
  const [registrationId, setRegistrationId] = useState<string | null>(null);
  const [resendAfter, setResendAfter] = useState(60);
  const [accountId, setAccountId] = useState<string | null>(accountFromLink);
  const [paymentUrl, setPaymentUrl] = useState<string | null>(null);
  const [paymentFailed, setPaymentFailed] = useState(paid === "0");
  const [slow, setSlow] = useState(false);
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);
  const [captchaToken, setCaptchaToken] = useState<string | null>(null);
  const [captchaRound, setCaptchaRound] = useState(0);
  const [pending, startTransition] = useTransition();
  const [leaving, startLeaving] = useTransition();

  useRegistrationEffects({
    step,
    accountId,
    router,
    setAccountId,
    setKind,
    setPaymentFailed,
    setPaymentUrl,
    setSlow,
    setStep,
  });

  const actions = useRegistrationActions({
    t,
    kind,
    inn,
    details,
    siteKey,
    captchaToken,
    accountId,
    paymentUrl,
    setCaptchaRound,
    setCaptchaToken,
    setCompany,
    setDetails,
    setLocalError,
    setPaymentUrl,
    setRefusal,
    setRegistrationId,
    setResendAfter,
    setStep,
    startLeaving,
    startTransition,
  });

  return {
    t,
    step,
    setStep,
    kind,
    setKind,
    company,
    setCompany,
    inn,
    setInn,
    details,
    setDetails,
    registrationId,
    resendAfter,
    accountId,
    setAccountId,
    paymentUrl,
    setPaymentUrl,
    paymentFailed,
    setPaymentFailed,
    slow,
    refusal,
    localError,
    siteKey,
    captchaToken,
    setCaptchaToken,
    captchaRound,
    pending,
    leaving,
    ...actions,
  };
}
