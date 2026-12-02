"use client";

import { ShieldCheck } from "lucide-react";

import { accessToken } from "../model/session";
import { useRegistrationFlow } from "../model/use-registration-flow";
import { CheckingStep } from "./register-checking-step";
import { CodeStep } from "./register-code-step";
import { CompanyStep } from "./register-company-step";
import { DetailsStep } from "./register-details-step";
import { BrandPanel, MobileHeader, StepHeader } from "./register-layout";
import { PaymentStep } from "./register-payment-step";
import { RoleStep } from "./register-role-step";
import { descriptionOf, STEP_NUMBERS, titleOf } from "./register-step-meta";

/**
 * Self-service registration of a legal entity or an entrepreneur: role, INN and the company DaData
 * returns, contacts and password, the email code, then the 5 000 ₽ subscription.
 */
export function RegisterScreen() {
  const flow = useRegistrationFlow();
  const { t, step, leave, leaving } = flow;
  const stepNumber = STEP_NUMBERS[step];
  const title = titleOf(step, t);
  const description = descriptionOf(step, t);
  const hasSession = accessToken() !== null;

  return (
    <main className="relative min-h-dvh overflow-x-clip bg-background text-foreground selection:bg-primary selection:text-primary-foreground">
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="absolute end-[-12%] -top-56 size-[46rem] rounded-full bg-primary/10 blur-[130px]" />
        <div className="mask-[radial-gradient(ellipse_at_center,black,transparent_78%)] absolute inset-0 bg-[linear-gradient(to_right,var(--border)_1px,transparent_1px),linear-gradient(to_bottom,var(--border)_1px,transparent_1px)] bg-size-[76px_76px]" />
      </div>

      <div className="relative mx-auto grid min-h-dvh w-full max-w-[1560px] lg:grid-cols-[minmax(0,1fr)_minmax(560px,0.95fr)]">
        <BrandPanel stepNumber={stepNumber} t={t} />

        <section className="flex min-h-dvh flex-col px-5 pt-5 pb-8 sm:px-8 lg:px-14 lg:py-10">
          <MobileHeader stepNumber={stepNumber} t={t} />

          <div className="flex flex-1 items-center justify-center py-7 lg:py-10">
            <div className="w-full max-w-[560px]">
              <div
                key={step}
                className="motion-safe:fade-in-0 motion-safe:slide-in-from-bottom-4 motion-safe:animate-in motion-safe:duration-500"
              >
                <StepHeader stepNumber={stepNumber} title={title} description={description} t={t} />

                {step === "role" ? (
                  <RoleStep kind={flow.kind} onPick={flow.setKind} onNext={() => flow.setStep("company")} t={t} />
                ) : null}

                {step === "company" ? (
                  <CompanyStep
                    company={flow.company}
                    inn={flow.inn}
                    onInn={flow.setInn}
                    pending={flow.pending}
                    localError={flow.localError}
                    refusal={flow.refusal}
                    onFind={flow.findCompany}
                    onNext={() => flow.setStep("details")}
                    onChangeCompany={() => {
                      flow.setCompany(null);
                      flow.setInn("");
                    }}
                    onBack={() => flow.setStep("role")}
                    t={t}
                  />
                ) : null}

                {step === "details" ? (
                  <DetailsStep
                    company={flow.company}
                    details={flow.details}
                    setDetails={flow.setDetails}
                    siteKey={flow.siteKey}
                    captchaToken={flow.captchaToken}
                    captchaRound={flow.captchaRound}
                    onCaptcha={flow.setCaptchaToken}
                    localError={flow.localError}
                    refusal={flow.refusal}
                    pending={flow.pending}
                    onSubmit={flow.sendCode}
                    onBack={() => flow.setStep("company")}
                    t={t}
                  />
                ) : null}

                {step === "code" && flow.registrationId !== null ? (
                  <CodeStep
                    registrationId={flow.registrationId}
                    email={flow.details.email}
                    resendAfter={flow.resendAfter}
                    onVerified={(verified) => {
                      flow.setAccountId(verified.account_id);
                      flow.setPaymentUrl(null);
                      flow.setPaymentFailed(false);
                      flow.setStep("payment");
                    }}
                    onBack={() => flow.setStep("details")}
                  />
                ) : null}

                {step === "payment" ? (
                  <PaymentStep
                    paymentFailed={flow.paymentFailed}
                    refusal={flow.refusal}
                    pending={flow.pending}
                    accountId={flow.accountId}
                    hasPaymentUrl={flow.paymentUrl !== null}
                    leaving={leaving}
                    onPay={flow.pay}
                    onLeave={leave}
                    t={t}
                  />
                ) : null}

                {step === "checking" ? (
                  <CheckingStep
                    slow={flow.slow}
                    leaving={leaving}
                    onReload={() => window.location.reload()}
                    onLeave={leave}
                    t={t}
                  />
                ) : null}
              </div>

              <footer className="mt-10 flex flex-col gap-3 border-border border-t pt-4 text-muted-foreground text-xs sm:flex-row sm:items-center sm:justify-between">
                <span className="inline-flex items-center gap-2">
                  <ShieldCheck className="size-3.5" aria-hidden="true" />
                  {t("footer.secure")}
                </span>
                {hasSession ? null : (
                  <span className="inline-flex flex-wrap items-center gap-x-2">
                    <span>{t("login")}</span>
                    <button
                      type="button"
                      disabled={leaving}
                      onClick={() => leave("/app/login")}
                      className="font-medium text-foreground underline-offset-4 hover:underline disabled:opacity-50"
                    >
                      {t("loginAction")}
                    </button>
                  </span>
                )}
              </footer>
            </div>
          </div>
        </section>
      </div>
    </main>
  );
}
