import type { Dispatch, SetStateAction } from "react";
import { useEffect, useRef } from "react";

import type { useRouter } from "@/lib/navigation";

import { portalHomeOf } from "../domain/portal-role";
import { loadPortalAccess } from "./portal-session";
import { pendingRegistration, registrationPayment } from "./registration-requests";
import type { Kind, Step } from "./registration-state";
import { accessToken } from "./session";

type EffectsArgs = {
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

  // A signed-in person resumes their pending account; the payment return is read from the address at mount.
  useEffect(() => {
    if (resumed.current) return;
    resumed.current = true;
    if (accessToken() === null) return;
    void pendingRegistration()
      .then((waiting) => {
        setAccountId(waiting.account_id);
        setKind("store");
        setPaymentUrl(waiting.payment_url);
        setStep("payment");
      })
      .catch(() => undefined);
  }, [setAccountId, setKind, setPaymentUrl, setStep]);

  // While the provider's confirmation travels to the webhook, the page asks for the invoice state.
  useEffect(() => {
    if (step !== "checking" || accountId === null) return;
    let cancelled = false;
    let running = false;
    const begun = Date.now();
    const poll = async () => {
      if (cancelled || running) return;
      running = true;
      // A lost poll is not a lost payment: the next one asks again.
      const state = await registrationPayment(accountId).catch(() => null);
      running = false;
      if (cancelled || state === null) return;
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
      if (Date.now() - begun > 90_000) setSlow(true);
    };
    const timer = window.setInterval(() => void poll(), 2_000);
    void poll();
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [accountId, router, setPaymentFailed, setPaymentUrl, setSlow, setStep, step]);
}
