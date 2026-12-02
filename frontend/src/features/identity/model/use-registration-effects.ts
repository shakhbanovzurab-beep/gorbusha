import type { Dispatch, SetStateAction } from "react";
import { useEffect, useRef } from "react";

import type { useRouter } from "@/lib/navigation";

import { portalHomeOf } from "../domain/portal-role";
import { loadPortalAccess } from "./portal-session";
import { pendingRegistration, registrationPayment } from "./registration-requests";
import type { Kind, Step } from "./registration-state";
import { accessToken } from "./session";

type EffectsArgs = {
  accountFromLink: string | null;
  paid: string | null;
  step: Step;
  accountId: string | null;
  router: ReturnType<typeof useRouter>;
  setAccountId: Dispatch<SetStateAction<string | null>>;
  setKind: Dispatch<SetStateAction<Kind | null>>;
  setPaymentFailed: Dispatch<SetStateAction<boolean>>;
  setPaymentUrl: Dispatch<SetStateAction<string | null>>;
  setSlow: Dispatch<SetStateAction<boolean>>;
  setStep: Dispatch<SetStateAction<Step>>;
};

/** Scroll, resume and payment polling for the registration wizard. */
export function useRegistrationEffects({
  accountFromLink,
  paid,
  step,
  accountId,
  router,
  setAccountId,
  setKind,
  setPaymentFailed,
  setPaymentUrl,
  setSlow,
  setStep,
}: EffectsArgs) {
  const resumed = useRef<boolean>(false);

  // Each step starts from the same place: the page returns to the top and the content enters from below.
  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: 0, behavior: reduce ? "auto" : "smooth" });
  }, []);

  // A return from T-Bank keeps the account in the query; a signed-in person resumes their pending account.
  useEffect(() => {
    if (resumed.current) return;
    resumed.current = true;
    if (accountFromLink !== null && (paid === "1" || paid === "0")) {
      setAccountId(accountFromLink);
      if (paid === "0") setPaymentUrl(null);
      setStep(paid === "1" ? "checking" : "payment");
      return;
    }
    if (accessToken() === null) return;
    void pendingRegistration()
      .then((waiting) => {
        setAccountId(waiting.account_id);
        setKind(waiting.kind === "store" ? "store" : "supplier");
        setPaymentUrl(waiting.payment_url);
        setStep("payment");
      })
      .catch(() => undefined);
  }, [accountFromLink, paid, setAccountId, setKind, setPaymentUrl, setStep]);

  // While the provider's confirmation travels to the webhook, the page asks for the invoice state.
  useEffect(() => {
    if (step !== "checking" || accountId === null) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const begun = Date.now();
    const tick = async () => {
      try {
        const state = await registrationPayment(accountId);
        if (cancelled) return;
        if (state.status === "paid") {
          const access = await loadPortalAccess(true);
          if (!cancelled) router.replace(portalHomeOf(access?.roles ?? ["supplier"], null));
          return;
        }
        if (state.status === "failed") {
          setPaymentFailed(true);
          setPaymentUrl(null);
          setStep("payment");
          return;
        }
      } catch {
        // A lost poll is not a lost payment: the next one asks again.
      }
      if (Date.now() - begun > 90_000) {
        setSlow(true);
        return;
      }
      timer = setTimeout(() => void tick(), 2_000);
    };
    void tick();
    return () => {
      cancelled = true;
      if (timer !== undefined) clearTimeout(timer);
    };
  }, [accountId, router, setPaymentFailed, setPaymentUrl, setSlow, setStep, step]);
}
