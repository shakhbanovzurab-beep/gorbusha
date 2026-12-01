"use client";

import { type ReactNode, useEffect, useRef, useState, useTransition } from "react";

import { cn } from "cn";
import { ArrowRight, ArrowUpRight, Building2, Check, ChevronLeft, Mail, ShieldCheck, Store } from "lucide-react";
import { IMaskInput } from "react-imask";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Input, inputClassName } from "@/components/ui/input";
import { InputOTP, InputOTPGroup, InputOTPSlot } from "@/components/ui/input-otp";
import { Label } from "@/components/ui/label";
import { Spinner } from "@/components/ui/spinner";
import { useRouter, useSearchParams } from "@/lib/navigation";

import {
  type CompanyLookupAnswer,
  lookupCompany,
  pendingRegistration,
  registrationPayment,
  resendRegistration,
  startRegistration,
  startRegistrationPayment,
  verifyRegistration,
} from "../api/registration-api";
import { type CountryCode, needsCrossBorderConsent } from "../domain/countries";
import { isValidEmail } from "../domain/email";
import { acceptablePassword } from "../domain/password-rules";
import { isCompletePhone, PHONE_MASK } from "../domain/phone";
import { portalHomeOf } from "../domain/portal-role";
import { attempt, type Refusal } from "../model/outcome";
import { loadPortalAccess } from "../model/portal-session";
import { accessToken, signedIn, signOut } from "../model/session";
import { turnstileSiteKey } from "../model/turnstile-host";
import { Captcha } from "./captcha";
import { ConsentChecks } from "./consent-checks";
import { CountryField } from "./country-field";
import { PasswordStrength } from "./password-strength";
import { ProblemMessage } from "./problem-message";

const CODE_LENGTH = 6;
const CODE_SLOTS = [0, 1, 2, 3, 4, 5] as const;
const INN = /^(?:\d{10}|\d{12})$/;
const TOTAL_STEPS = 5;

const STEPS = [
  { id: "role", number: 1 },
  { id: "company", number: 2 },
  { id: "details", number: 3 },
  { id: "code", number: 4 },
  { id: "payment", number: 5 },
] as const;

const KINDS = [
  { id: "supplier", icon: Building2 },
  { id: "store", icon: Store },
] as const;

type Kind = (typeof KINDS)[number]["id"];
type Step = "role" | "company" | "details" | "code" | "payment" | "checking";
type Translate = ReturnType<typeof useTranslations<"identityRegister">>;

interface Details {
  fullName: string;
  email: string;
  password: string;
  phone: string;
  country: CountryCode;
  consents: { personalData: boolean; crossBorder: boolean; marketing: boolean };
}

const START: Details = {
  fullName: "",
  email: "",
  password: "",
  phone: "",
  country: "RU",
  consents: { personalData: false, crossBorder: false, marketing: false },
};

/**
 * Self-service registration of a legal entity or an entrepreneur: role, INN and the company DaData
 * returns, contacts and password, the email code, then the 5 000 ₽ subscription.
 */
export function RegisterScreen() {
  const t = useTranslations("identityRegister");
  const router = useRouter();
  const params = useSearchParams();
  const paid = params.get("paid");
  const accountFromLink = params.get("account_id");
  const siteKey = turnstileSiteKey();
  const [step, setStep] = useState<Step>("role");
  const [kind, setKind] = useState<Kind | null>(null);
  const [company, setCompany] = useState<CompanyLookupAnswer | null>(null);
  const [inn, setInn] = useState("");
  const [details, setDetails] = useState<Details>(START);
  const [registrationId, setRegistrationId] = useState<string | null>(null);
  const [resendAfter, setResendAfter] = useState(60);
  const [accountId, setAccountId] = useState<string | null>(null);
  const [paymentUrl, setPaymentUrl] = useState<string | null>(null);
  const [paymentFailed, setPaymentFailed] = useState(paid === "0");
  const [slow, setSlow] = useState(false);
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);
  const [captchaToken, setCaptchaToken] = useState<string | null>(null);
  const [captchaRound, setCaptchaRound] = useState(0);
  const [pending, startTransition] = useTransition();
  const [leaving, startLeaving] = useTransition();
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
  }, [accountFromLink, paid]);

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
  }, [accountId, router, step]);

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

  const stepNumber = STEP_NUMBERS[step];
  const title = titleOf(step, t);
  const description = descriptionOf(step, t);
  const payLabel = paymentLabel(pending, paymentUrl !== null, t);
  const hasSession = accessToken() !== null;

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
                  <div className="mt-8">
                    <div className="grid gap-3 sm:grid-cols-2">
                      {KINDS.map(({ id, icon: Icon }) => {
                        const selected = kind === id;
                        return (
                          <button
                            key={id}
                            type="button"
                            aria-pressed={selected}
                            onClick={() => setKind(id)}
                            className={cn(
                              "group relative flex min-h-[11rem] flex-col rounded-[1.6rem] border p-5 text-start transition-all duration-300 focus-visible:outline-2 focus-visible:outline-foreground focus-visible:outline-offset-2",
                              selected
                                ? "border-foreground bg-foreground text-background"
                                : "border-border bg-card/60 hover:-translate-y-1 hover:border-foreground/35 hover:bg-card",
                            )}
                          >
                            <span
                              className={cn(
                                "grid size-11 place-items-center rounded-full transition-colors",
                                selected ? "bg-background text-foreground" : "bg-foreground text-background",
                              )}
                            >
                              <Icon className="size-5" aria-hidden="true" />
                            </span>
                            <ArrowUpRight
                              aria-hidden="true"
                              className={cn(
                                "absolute end-4 top-4 size-4 transition-transform duration-300 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 rtl:-scale-x-100",
                                selected ? "text-background" : "text-muted-foreground",
                              )}
                            />
                            <span className="mt-auto pt-8 font-semibold text-lg tracking-tight">{t(`role.${id}`)}</span>
                            <span
                              className={cn("mt-1 text-sm", selected ? "text-background/55" : "text-muted-foreground")}
                            >
                              {t(`role.${id}Hint`)}
                            </span>
                            <span
                              className={cn(
                                "absolute end-5 bottom-5 grid size-6 place-items-center rounded-full border transition-colors",
                                selected
                                  ? "border-background bg-background text-foreground"
                                  : "border-border text-transparent",
                              )}
                            >
                              <Check className="size-3.5" aria-hidden="true" />
                            </span>
                          </button>
                        );
                      })}
                    </div>
                    <Button
                      size="lg"
                      className="mt-5 h-12 w-full rounded-full text-sm"
                      disabled={kind === null}
                      onClick={() => setStep("company")}
                    >
                      {t("role.next")}
                      <ArrowRight data-icon="inline-end" className="size-4 rtl:-scale-x-100" />
                    </Button>
                  </div>
                ) : null}

                {step === "company" ? (
                  <div className="mt-8">
                    {company === null ? (
                      <div className="flex flex-col gap-4">
                        <Field id="registration-inn" label={t("company.inn")}>
                          <Input
                            id="registration-inn"
                            inputMode="numeric"
                            autoComplete="off"
                            dir="ltr"
                            maxLength={12}
                            value={inn}
                            onChange={(event) => setInn(event.target.value.replace(/\D/g, ""))}
                            placeholder="500100732259"
                            className="h-16 rounded-2xl bg-card px-5 font-mono text-2xl tracking-[0.18em] placeholder:text-muted-foreground/50"
                          />
                        </Field>
                        {localError === null ? null : <InlineError>{localError}</InlineError>}
                        {refusal === null ? null : <ErrorPanel refusal={refusal} />}
                        <Button
                          size="lg"
                          className="h-12 rounded-full text-sm"
                          disabled={pending || !INN.test(inn.trim())}
                          onClick={findCompany}
                        >
                          {pending ? <Spinner data-icon="inline-start" /> : null}
                          {pending ? t("company.searching") : t("company.find")}
                          {pending ? null : <ArrowRight data-icon="inline-end" className="size-4 rtl:-scale-x-100" />}
                        </Button>
                        <Button
                          variant="ghost"
                          className="rounded-full text-muted-foreground"
                          onClick={() => setStep("role")}
                        >
                          <ChevronLeft data-icon="inline-start" className="rtl:-scale-x-100" />
                          {t("company.back")}
                        </Button>
                      </div>
                    ) : (
                      <div className="flex flex-col gap-4">
                        <CompanyDossier company={company} t={t} />
                        <Button size="lg" className="h-12 rounded-full text-sm" onClick={() => setStep("details")}>
                          {t("company.next")}
                          <ArrowRight data-icon="inline-end" className="size-4 rtl:-scale-x-100" />
                        </Button>
                        <Button
                          variant="ghost"
                          className="rounded-full text-muted-foreground"
                          onClick={() => {
                            setCompany(null);
                            setInn("");
                          }}
                        >
                          <ChevronLeft data-icon="inline-start" className="rtl:-scale-x-100" />
                          {t("company.change")}
                        </Button>
                      </div>
                    )}
                  </div>
                ) : null}

                {step === "details" ? (
                  <div className="mt-7 flex flex-col gap-5">
                    {company === null ? null : <CompanyChip company={company} t={t} />}

                    <div className="grid gap-4 sm:grid-cols-2">
                      <Field id="registration-name" label={t("details.fullName")}>
                        <Input
                          id="registration-name"
                          autoComplete="name"
                          value={details.fullName}
                          onChange={(event) => setDetails({ ...details, fullName: event.target.value })}
                          placeholder={t("details.fullNamePlaceholder")}
                          className="h-12 rounded-xl bg-card"
                        />
                      </Field>
                      <Field id="registration-phone" label={t("details.phone")}>
                        <IMaskInput
                          id="registration-phone"
                          type="tel"
                          inputMode="tel"
                          autoComplete="tel"
                          dir="ltr"
                          required
                          mask={PHONE_MASK}
                          lazy={false}
                          placeholderChar="_"
                          value={details.phone}
                          onAccept={(value, mask) =>
                            setDetails({
                              ...details,
                              phone: mask.unmaskedValue ? value : "",
                            })
                          }
                          className={cn(inputClassName, "h-12 rounded-xl bg-card")}
                        />
                      </Field>
                    </div>

                    <Field id="registration-email" label={t("details.email")}>
                      <Input
                        id="registration-email"
                        type="email"
                        inputMode="email"
                        autoComplete="email"
                        dir="ltr"
                        value={details.email}
                        onChange={(event) => setDetails({ ...details, email: event.target.value })}
                        placeholder={t("details.emailPlaceholder")}
                        className="h-12 rounded-xl bg-card"
                      />
                    </Field>

                    <div className="flex flex-col gap-2">
                      <Field id="registration-password" label={t("details.password")}>
                        <Input
                          id="registration-password"
                          type="password"
                          autoComplete="new-password"
                          value={details.password}
                          onChange={(event) => setDetails({ ...details, password: event.target.value })}
                          placeholder={t("details.passwordPlaceholder")}
                          className="h-12 rounded-xl bg-card"
                        />
                      </Field>
                      <PasswordStrength password={details.password} />
                    </div>

                    <CountryField
                      id="registration-country"
                      value={details.country}
                      onChange={(country) =>
                        setDetails({
                          ...details,
                          country,
                          consents: {
                            ...details.consents,
                            crossBorder: needsCrossBorderConsent(country) && details.consents.crossBorder,
                          },
                        })
                      }
                    />

                    <div className="rounded-2xl border border-border bg-card/50 p-4">
                      <p className="mb-3 font-medium text-[10px] text-muted-foreground uppercase tracking-[0.22em]">
                        {t("details.consents")}
                      </p>
                      <ConsentChecks
                        id="registration-consents"
                        value={details.consents}
                        crossBorder={needsCrossBorderConsent(details.country)}
                        onChange={(consents) => setDetails({ ...details, consents })}
                      />
                    </div>

                    {siteKey === null ? null : <Captcha key={captchaRound} onToken={setCaptchaToken} />}
                    {localError === null ? null : <InlineError>{localError}</InlineError>}
                    {refusal === null ? null : <ErrorPanel refusal={refusal} />}

                    <Button
                      size="lg"
                      className="h-12 rounded-full text-sm"
                      disabled={
                        pending ||
                        !details.consents.personalData ||
                        (needsCrossBorderConsent(details.country) && !details.consents.crossBorder) ||
                        (siteKey !== null && captchaToken === null)
                      }
                      onClick={sendCode}
                    >
                      {pending ? <Spinner data-icon="inline-start" /> : null}
                      {t("details.submit")}
                      {pending ? null : <ArrowRight data-icon="inline-end" className="size-4 rtl:-scale-x-100" />}
                    </Button>
                    <Button
                      variant="ghost"
                      className="rounded-full text-muted-foreground"
                      onClick={() => setStep("company")}
                    >
                      <ChevronLeft data-icon="inline-start" className="rtl:-scale-x-100" />
                      {t("details.back")}
                    </Button>
                  </div>
                ) : null}

                {step === "code" && registrationId !== null ? (
                  <CodeStep
                    registrationId={registrationId}
                    email={details.email}
                    resendAfter={resendAfter}
                    onVerified={(verified) => {
                      setAccountId(verified.account_id);
                      setPaymentUrl(null);
                      setPaymentFailed(false);
                      setStep("payment");
                    }}
                    onBack={() => setStep("details")}
                  />
                ) : null}

                {step === "payment" ? (
                  <div className="mt-8 flex flex-col gap-5">
                    {paymentFailed ? <InlineError>{t("payment.failed")}</InlineError> : null}
                    <div className="relative overflow-hidden rounded-[2rem] bg-foreground p-7 text-background">
                      <div
                        aria-hidden="true"
                        className="absolute -end-12 -top-12 size-44 rounded-full bg-background/10 blur-3xl"
                      />
                      <div className="relative flex items-center justify-between gap-4">
                        <span className="text-[10px] text-background/45 uppercase tracking-[0.3em]">
                          {t("payment.title")}
                        </span>
                        <span className="rounded-full border border-background/15 px-3 py-1 text-[10px] text-background/55 uppercase tracking-[0.18em]">
                          {t("brand.name")}
                        </span>
                      </div>
                      <p
                        className="relative mt-8 text-[clamp(3.5rem,8vw,5rem)] leading-none"
                        style={{ fontFamily: "var(--font-wordmark)" }}
                      >
                        {t("payment.price")}
                      </p>
                      <p className="relative mt-1 text-background/45 text-sm">{t("payment.month")}</p>
                      <p className="relative mt-5 max-w-xs text-background/55 text-sm leading-relaxed">
                        {t("payment.description")}
                      </p>
                      <div className="relative mt-6 flex items-center gap-2 border-background/10 border-t pt-4 text-background/60 text-xs">
                        <ShieldCheck className="size-4" aria-hidden="true" />
                        {t("payment.includes")}
                      </div>
                    </div>
                    <p className="text-muted-foreground text-xs leading-relaxed">{t("payment.hint")}</p>
                    {refusal === null ? null : <ErrorPanel refusal={refusal} />}
                    <Button
                      size="lg"
                      className="h-12 rounded-full text-sm"
                      disabled={pending || accountId === null}
                      onClick={pay}
                    >
                      {pending ? <Spinner data-icon="inline-start" /> : null}
                      {payLabel}
                      {pending ? null : <ArrowUpRight data-icon="inline-end" className="size-4 rtl:-scale-x-100" />}
                    </Button>
                    <LeaveActions leaving={leaving} onLeave={leave} />
                  </div>
                ) : null}

                {step === "checking" ? (
                  <div className="mt-10 flex flex-col items-center gap-6 py-8 text-center">
                    <span className="relative grid size-24 place-items-center rounded-full bg-foreground">
                      <span className="absolute inset-0 rounded-full bg-background/30 motion-safe:animate-ping" />
                      <span className="size-10 rounded-full bg-background motion-safe:animate-pulse" />
                    </span>
                    {slow ? (
                      <>
                        <p aria-live="polite" className="max-w-sm text-muted-foreground text-sm leading-relaxed">
                          {t("paid.slow")}
                        </p>
                        <Button className="h-12 rounded-full px-6 text-sm" onClick={() => window.location.reload()}>
                          {t("paid.refresh")}
                        </Button>
                      </>
                    ) : (
                      <p aria-live="polite" className="max-w-sm text-muted-foreground text-sm leading-relaxed">
                        {t("paid.description")}
                      </p>
                    )}
                    <LeaveActions leaving={leaving} onLeave={leave} />
                  </div>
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

/** The dark editorial half: wordmark, oversized statement, the step rail and the closing line. */
function BrandPanel({ stepNumber, t }: { stepNumber: number; t: Translate }) {
  return (
    <aside className="relative isolate hidden overflow-hidden bg-foreground px-12 py-10 text-background lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col">
      <div
        aria-hidden="true"
        className="mask-[radial-gradient(ellipse_at_center,black_10%,transparent_72%)] absolute inset-0 -z-10 bg-[linear-gradient(to_right,var(--background)_1px,transparent_1px),linear-gradient(to_bottom,var(--background)_1px,transparent_1px)] bg-size-[64px_64px] opacity-10"
      />
      <div
        aria-hidden="true"
        className="absolute -end-40 top-1/3 -z-10 size-[30rem] rounded-full bg-background/5 blur-[110px]"
      />

      <div className="flex items-center justify-between">
        <span className="text-2xl uppercase tracking-[0.18em]" style={{ fontFamily: "var(--font-wordmark)" }}>
          {t("brand.name")}
        </span>
        <span className="text-[10px] text-background/35 uppercase tracking-[0.3em]">{t("brand.established")}</span>
      </div>

      <div className="mt-24">
        <h2
          className="text-[clamp(4.5rem,7vw,8rem)] uppercase leading-[0.82] tracking-[-0.01em]"
          style={{ fontFamily: "var(--font-wordmark)" }}
        >
          <span className="block">{t("brand.headline")}</span>
          <span className="mt-[0.08em] block text-transparent" style={{ WebkitTextStroke: "2px var(--background)" }}>
            {t("brand.headlineAccent")}
          </span>
        </h2>
      </div>

      <StepRail stepNumber={stepNumber} t={t} />

      <div className="mt-auto border-background/10 border-t pt-5">
        <div className="flex items-center gap-3 text-[10px] text-background/30 uppercase tracking-[0.26em]">
          <span className="size-1.5 rounded-full bg-background" />
          {t("brand.marquee")}
        </div>
      </div>
    </aside>
  );
}

function StepRail({ stepNumber, t }: { stepNumber: number; t: Translate }) {
  return (
    <ol className="mt-12 flex flex-col gap-3.5">
      {STEPS.map((step) => {
        const done = step.number < stepNumber;
        const current = step.number === stepNumber;
        return (
          <li
            key={step.id}
            aria-current={current ? "step" : undefined}
            className={cn("flex items-center gap-4 transition-opacity duration-500", !done && !current && "opacity-40")}
          >
            <span
              className={cn(
                "w-6 font-mono text-[10px] tabular-nums",
                current ? "text-background" : "text-background/50",
              )}
            >
              0{step.number}
            </span>
            <span className={cn("h-px flex-1 transition-colors duration-500", railLine(done, current))} />
            <span
              className={cn(
                "min-w-24 text-end text-[10px] uppercase tracking-[0.22em]",
                current ? "text-background" : "text-background/50",
              )}
            >
              {stepLabel(step.id, t)}
            </span>
            {done ? (
              <Check className="size-3 text-background" aria-hidden="true" />
            ) : (
              <span className={cn("size-1.5 rounded-full", current ? "bg-background" : "bg-background/20")} />
            )}
          </li>
        );
      })}
    </ol>
  );
}

function MobileHeader({ stepNumber, t }: { stepNumber: number; t: Translate }) {
  return (
    <div className="lg:hidden">
      <div className="flex items-center justify-between">
        <span className="text-lg uppercase tracking-[0.16em]" style={{ fontFamily: "var(--font-wordmark)" }}>
          {t("brand.name")}
        </span>
        <span className="font-mono text-[10px] text-muted-foreground uppercase tracking-[0.18em]">
          {t("step", { step: String(stepNumber), total: String(TOTAL_STEPS) })}
        </span>
      </div>
      <div className="mt-4 h-1 overflow-hidden rounded-full bg-border">
        <div
          className="h-full rounded-full bg-foreground transition-[width] duration-500 ease-out"
          style={{ width: `${(stepNumber / TOTAL_STEPS) * 100}%` }}
        />
      </div>
    </div>
  );
}

function StepHeader({
  stepNumber,
  title,
  description,
  t,
}: {
  stepNumber: number;
  title: string;
  description: string;
  t: Translate;
}) {
  return (
    <header className="flex items-start justify-between gap-4">
      <div className="min-w-0">
        <p className="inline-flex items-center gap-2 text-[10px] text-muted-foreground uppercase tracking-[0.28em]">
          <span className="size-1.5 rounded-full bg-foreground" />
          {t("step", { step: String(stepNumber), total: String(TOTAL_STEPS) })}
        </p>
        <h1 className="mt-3 max-w-[14ch] font-semibold text-[clamp(2.2rem,4.6vw,3.6rem)] leading-[0.96] tracking-[-0.055em]">
          {title}
        </h1>
        {description ? (
          <p className="mt-4 max-w-md text-muted-foreground text-sm leading-relaxed">{description}</p>
        ) : null}
      </div>
      <span
        className="hidden select-none text-[clamp(4rem,7vw,6rem)] text-foreground/10 leading-none sm:block"
        style={{ fontFamily: "var(--font-wordmark)" }}
      >
        0{stepNumber}
      </span>
    </header>
  );
}

function Field({ id, label, children }: { id: string; label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={id} className="font-medium text-[10px] text-muted-foreground uppercase tracking-[0.2em]">
        {label}
      </Label>
      {children}
    </div>
  );
}

function InlineError({ children }: { children: ReactNode }) {
  return (
    <p
      role="alert"
      className="rounded-xl border border-destructive/20 bg-destructive/5 px-3 py-2 text-destructive text-sm"
    >
      {children}
    </p>
  );
}

function ErrorPanel({ refusal }: { refusal: Refusal }) {
  return (
    <div className="rounded-xl border border-destructive/20 bg-destructive/5 px-4 py-3">
      <ProblemMessage refusal={refusal} />
    </div>
  );
}

function CompanyDossier({ company, t }: { company: CompanyLookupAnswer; t: Translate }) {
  const individual = company.inn.length === 12;
  const rows: [string, string][] = [
    [t("fields.legalName"), company.legal_name],
    [t("company.inn"), company.inn],
    [individual ? t("fields.ogrnip") : t("fields.ogrn"), company.ogrn],
    [t("fields.address"), company.address],
  ];
  if (company.kpp.trim().length > 0) rows.push([t("fields.kpp"), company.kpp]);
  if (!individual && company.contact_name.trim().length > 0) {
    rows.push([t("fields.contact"), company.contact_name]);
  }
  return (
    <div className="overflow-hidden rounded-[1.6rem] border border-border bg-card">
      <div className="flex items-start justify-between gap-4 bg-foreground px-5 py-5 text-background">
        <div className="min-w-0">
          <p className="text-[10px] text-background/40 uppercase tracking-[0.28em]">{t("company.card")}</p>
          <p className="mt-2 truncate font-semibold text-xl tracking-tight">{company.name}</p>
        </div>
        <span className="shrink-0 rounded-full bg-background px-3 py-1 font-semibold text-[10px] text-foreground uppercase tracking-[0.12em]">
          {individual ? t("company.entrepreneur") : t("company.legalEntity")}
        </span>
      </div>
      <dl className="divide-y divide-border px-5">
        {rows
          .filter(([, value]) => value.trim().length > 0)
          .map(([label, value]) => (
            <div key={label} className="grid grid-cols-[7.5rem_1fr] gap-4 py-3 text-sm">
              <dt className="text-[10px] text-muted-foreground uppercase tracking-[0.14em]">{label}</dt>
              <dd className="min-w-0 break-words font-medium">{value}</dd>
            </div>
          ))}
      </dl>
    </div>
  );
}

function CompanyChip({ company, t }: { company: CompanyLookupAnswer; t: Translate }) {
  const individual = company.inn.length === 12;
  return (
    <div className="flex items-center gap-3 rounded-2xl border border-border bg-card/60 px-4 py-3">
      <span className="shrink-0 rounded-full bg-foreground px-2.5 py-1 font-semibold text-[10px] text-background uppercase tracking-[0.1em]">
        {individual ? t("company.entrepreneur") : t("company.legalEntity")}
      </span>
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium text-sm">{company.name}</p>
        <p className="text-muted-foreground text-xs">
          {t("company.inn")} {company.inn}
        </p>
      </div>
      <Check className="size-4 shrink-0 text-primary" aria-hidden="true" />
    </div>
  );
}

function LeaveActions({ leaving, onLeave }: { leaving: boolean; onLeave: (to: string) => void }) {
  const t = useTranslations("identityRegister");
  return (
    <div className="flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-xs">
      <button
        type="button"
        disabled={leaving}
        onClick={() => onLeave("/app/login")}
        className="font-medium text-foreground underline-offset-4 hover:underline disabled:opacity-50"
      >
        {t("payment.backToLogin")}
      </button>
      <span aria-hidden="true" className="text-border">
        ·
      </span>
      <button
        type="button"
        disabled={leaving}
        onClick={() => onLeave("/app/register")}
        className="font-medium text-foreground underline-offset-4 hover:underline disabled:opacity-50"
      >
        {t("payment.newCompany")}
      </button>
    </div>
  );
}

function CodeStep({
  registrationId,
  email,
  resendAfter,
  onVerified,
  onBack,
}: {
  registrationId: string;
  email: string;
  resendAfter: number;
  onVerified: (verified: { account_id: string }) => void;
  onBack: () => void;
}) {
  const t = useTranslations("identityRegister");
  const [code, setCode] = useState("");
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const [pending, startTransition] = useTransition();
  const [resendIn, setResendIn] = useState(resendAfter);

  useEffect(() => {
    if (resendIn <= 0) return;
    const timer = setTimeout(() => setResendIn((seconds) => seconds - 1), 1_000);
    return () => clearTimeout(timer);
  }, [resendIn]);

  const confirm = (value: string) =>
    startTransition(async () => {
      setRefusal(null);
      const outcome = await attempt(async () => {
        const verified = await verifyRegistration(registrationId, value);
        await signedIn(verified.access_token);
        return verified;
      });
      if (outcome.kind === "refused") {
        setRefusal(outcome);
        setCode("");
        return;
      }
      onVerified(outcome.value);
    });

  const resend = () =>
    startTransition(async () => {
      setRefusal(null);
      const outcome = await attempt(() => resendRegistration(registrationId));
      if (outcome.kind === "refused") {
        setRefusal(outcome);
        return;
      }
      setResendIn(outcome.value.resend_after_seconds);
    });

  return (
    <form
      className="mt-8 flex flex-col gap-5"
      onSubmit={(event) => {
        event.preventDefault();
        if (code.length === CODE_LENGTH) confirm(code);
      }}
    >
      <div className="flex items-center gap-3 rounded-2xl border border-border bg-card/60 px-4 py-3">
        <span className="grid size-9 place-items-center rounded-full bg-foreground text-background">
          <Mail className="size-4" aria-hidden="true" />
        </span>
        <p className="min-w-0 text-muted-foreground text-sm">{t("code.description", { email })}</p>
      </div>
      <div dir="ltr" className="flex justify-center">
        <InputOTP
          aria-label={t("code.submit")}
          maxLength={CODE_LENGTH}
          inputMode="numeric"
          pattern="^[0-9]*$"
          autoComplete="one-time-code"
          autoFocus
          value={code}
          disabled={pending}
          onChange={setCode}
          onComplete={confirm}
        >
          <InputOTPGroup>
            {CODE_SLOTS.map((slot) => (
              <InputOTPSlot
                key={slot}
                index={slot}
                className="size-12 rounded-xl border-border bg-card text-lg sm:size-14"
              />
            ))}
          </InputOTPGroup>
        </InputOTP>
      </div>
      {refusal === null ? null : <ErrorPanel refusal={refusal} />}
      <Button
        type="submit"
        size="lg"
        className="h-12 rounded-full text-sm"
        disabled={pending || code.length !== CODE_LENGTH}
      >
        {pending ? <Spinner data-icon="inline-start" /> : null}
        {t("code.submit")}
        {pending ? null : <ArrowRight data-icon="inline-end" className="size-4 rtl:-scale-x-100" />}
      </Button>
      <div className="flex flex-col items-center gap-1 text-sm">
        <Button type="button" variant="link" className="px-0 text-muted-foreground" onClick={onBack}>
          {t("code.back")}
        </Button>
        {resendIn > 0 ? (
          <span className="text-muted-foreground text-xs">
            {t("code.resendIn", { time: t("code.seconds", { seconds: String(resendIn) }) })}
          </span>
        ) : (
          <Button
            type="button"
            variant="link"
            className="px-0 text-muted-foreground"
            disabled={pending}
            onClick={resend}
          >
            {t("code.resend")}
          </Button>
        )}
      </div>
    </form>
  );
}

const _STEP_MOTION =
  "min-h-[26rem] motion-safe:animate-in motion-safe:fade-in-0 motion-safe:slide-in-from-bottom-3 motion-safe:duration-500 motion-safe:ease-out sm:min-h-[30rem]";

const STEP_NUMBERS: Record<Step, number> = {
  role: 1,
  company: 2,
  details: 3,
  code: 4,
  payment: 5,
  checking: 5,
};

function titleOf(step: Step, t: Translate): string {
  switch (step) {
    case "checking":
      return t("paid.title");
    case "payment":
      return t("payment.title");
    case "code":
      return t("code.title");
    case "details":
      return t("details.title");
    case "company":
      return t("company.title");
    default:
      return t("role.title");
  }
}

function descriptionOf(step: Step, t: Translate): string {
  return step === "details" ? t("details.hint") : "";
}

function stepLabel(id: (typeof STEPS)[number]["id"], t: Translate): string {
  switch (id) {
    case "role":
      return t("steps.role");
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

function railLine(done: boolean, current: boolean): string {
  if (current) return "bg-background";
  return done ? "bg-background/55" : "bg-background/15";
}

function paymentLabel(pending: boolean, hasUrl: boolean, t: Translate): string {
  if (pending) return t("payment.paying");
  return hasUrl ? t("payment.continue") : t("payment.pay");
}
