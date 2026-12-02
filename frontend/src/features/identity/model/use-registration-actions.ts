import type { Dispatch, SetStateAction, TransitionStartFunction } from "react";

import type { useTranslations } from "use-intl";

import { isValidEmail } from "../domain/email";
import { acceptablePassword } from "../domain/password-rules";
import { isCompletePhone } from "../domain/phone";
import type { Refusal } from "./outcome";
import { attempt } from "./outcome";
import {
  type CompanyLookupAnswer,
  lookupCompany,
  startRegistration,
  startRegistrationPayment,
} from "./registration-requests";
import { type Details, INN, type Kind, type Step } from "./registration-state";
import { accessToken, signOut } from "./session";

type ActionsArgs = {
  t: ReturnType<typeof useTranslations<"identityRegister">>;
  kind: Kind | null;
  inn: string;
  details: Details;
  siteKey: string | null;
  captchaToken: string | null;
  accountId: string | null;
  paymentUrl: string | null;
  setCaptchaRound: Dispatch<SetStateAction<number>>;
  setCaptchaToken: Dispatch<SetStateAction<string | null>>;
  setCompany: Dispatch<SetStateAction<CompanyLookupAnswer | null>>;
  setDetails: Dispatch<SetStateAction<Details>>;
  setLocalError: Dispatch<SetStateAction<string | null>>;
  setPaymentUrl: Dispatch<SetStateAction<string | null>>;
  setRefusal: Dispatch<SetStateAction<Refusal | null>>;
  setRegistrationId: Dispatch<SetStateAction<string | null>>;
  setResendAfter: Dispatch<SetStateAction<number>>;
  setStep: Dispatch<SetStateAction<Step>>;
  startLeaving: TransitionStartFunction;
  startTransition: TransitionStartFunction;
};

/** The wizard's commands: find the company, mail the code, pay, leave to another account. */
export function useRegistrationActions({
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
}: ActionsArgs) {
  const resetRefusal = () => {
    setRefusal(null);
    setLocalError(null);
  };

  const findCompany = () =>
    startTransition(async () => {
      resetRefusal();
      if (!INN.test(inn.trim())) {
        setLocalError(t("company.innInvalid"));
        return;
      }
      const outcome = await attempt(() => lookupCompany(inn.trim()));
      if (outcome.kind === "refused") {
        setRefusal(outcome);
        return;
      }
      const found = outcome.value;
      setCompany(found);
      if (found.inn.length === 12 && found.contact_name.trim().length > 0 && details.fullName.trim().length === 0) {
        setDetails((current) => ({ ...current, fullName: found.contact_name }));
      }
    });

  const sendCode = () =>
    startTransition(async () => {
      resetRefusal();
      const address = details.email.trim();
      if (details.fullName.trim().length === 0) {
        setLocalError(t("details.nameRequired"));
        return;
      }
      if (!isValidEmail(address)) {
        setLocalError(t("details.emailInvalid"));
        return;
      }
      if (!acceptablePassword(details.password)) {
        setLocalError(t("details.passwordTooShort"));
        return;
      }
      if (details.phone.trim().length === 0) {
        setLocalError(t("details.phoneRequired"));
        return;
      }
      if (!isCompletePhone(details.phone)) {
        setLocalError(t("details.phoneInvalid"));
        return;
      }
      if (siteKey !== null && captchaToken === null) {
        setLocalError(t("captcha"));
        return;
      }
      const outcome = await attempt(() =>
        startRegistration({
          email: address,
          password: details.password,
          full_name: details.fullName.trim(),
          account_kind: kind ?? "supplier",
          inn: inn.trim(),
          phone: details.phone.trim(),
          country: details.country,
          language: "ru",
          consents: {
            personal_data: details.consents.personalData,
            cross_border: details.consents.crossBorder,
            marketing: details.consents.marketing,
          },
          captcha_token: captchaToken,
          timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
        }),
      );
      if (outcome.kind === "refused") {
        setRefusal(outcome);
        if (siteKey !== null) {
          setCaptchaToken(null);
          setCaptchaRound((round) => round + 1);
        }
        return;
      }
      setRegistrationId(outcome.value.registration_id);
      setResendAfter(outcome.value.resend_after_seconds);
      setStep("code");
    });

  const pay = () =>
    startTransition(async () => {
      resetRefusal();
      if (accountId === null) return;
      if (paymentUrl !== null) {
        window.location.assign(paymentUrl);
        return;
      }
      const outcome = await attempt(() => startRegistrationPayment(accountId));
      if (outcome.kind === "refused") {
        setRefusal(outcome);
        return;
      }
      setPaymentUrl(outcome.value.payment_url);
      window.location.assign(outcome.value.payment_url);
    });

  const leave = (to: string) =>
    startLeaving(async () => {
      if (accessToken() !== null) {
        try {
          await signOut();
        } catch {
          // signOut clears the local session even when the server call is unreachable.
        }
      }
      // A full navigation resets the registration wizard: the same route with new
      // search params would otherwise keep the payment step mounted.
      window.location.assign(to);
    });

  return { findCompany, sendCode, pay, leave, resetRefusal };
}
