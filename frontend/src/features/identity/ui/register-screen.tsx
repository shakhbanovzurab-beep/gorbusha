"use client";

import { useEffect, useRef, useState, useTransition } from "react";

import { cn } from "cn";
import { Building2, Check, ChevronLeft, Store } from "lucide-react";
import { IMaskInput } from "react-imask";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, inputClassName } from "@/components/ui/input";
import { InputOTP, InputOTPGroup, InputOTPSlot } from "@/components/ui/input-otp";
import { Label } from "@/components/ui/label";
import { Spinner } from "@/components/ui/spinner";
import { Link, useRouter, useSearchParams } from "@/lib/navigation";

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
import { accessToken, signedIn } from "../model/session";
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

type Kind = "supplier" | "store";
type Step = "role" | "company" | "details" | "code" | "payment" | "checking";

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
 * Self-service registration of a legal entity: role, INN and the company DaData returns, contacts and
 * password, the email code, then the 5 000 ₽ subscription. The account is pending until T-Bank confirms.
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
  const resumed = useRef<boolean>(false);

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
  const description = descriptionOf(step, details.email, t);
  const payLabel = paymentLabel(pending, paymentUrl !== null, t);

  return (
    <main className="flex min-h-dvh items-center justify-center bg-muted/40 px-5 py-10">
      <section className="w-full max-w-lg">
        <Card className="gap-0 px-6 py-7 shadow-sm sm:px-8">
          <div className="flex flex-col items-center gap-2 pb-6 text-center">
            <p className="text-muted-foreground text-xs">
              {t("step", { step: String(stepNumber), total: String(TOTAL_STEPS) })}
            </p>
            <h1 className="font-semibold text-2xl tracking-tight">{title}</h1>
            {description ? <p className="text-balance text-muted-foreground text-sm">{description}</p> : null}
          </div>

          {step === "role" ? (
            <div className="flex flex-col gap-4">
              <div className="grid gap-3 sm:grid-cols-2">
                {(
                  [
                    { id: "supplier", icon: Building2 },
                    { id: "store", icon: Store },
                  ] as const
                ).map(({ id, icon: Icon }) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() => setKind(id)}
                    className={cn(
                      "flex flex-col items-start gap-2 rounded-xl border p-4 text-start transition-colors hover:bg-muted/40",
                      kind === id && "border-primary bg-primary/5",
                    )}
                  >
                    <Icon className="size-5" aria-hidden="true" />
                    <span className="font-medium">{t(`role.${id}`)}</span>
                    <span className="text-muted-foreground text-sm">{t(`role.${id}Hint`)}</span>
                  </button>
                ))}
              </div>
              <Button size="lg" className="h-11" disabled={kind === null} onClick={() => setStep("company")}>
                {t("role.next")}
              </Button>
            </div>
          ) : null}

          {step === "company" ? (
            <div className="flex flex-col gap-4">
              {company === null ? (
                <>
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="registration-inn">{t("company.inn")}</Label>
                    <Input
                      id="registration-inn"
                      inputMode="numeric"
                      autoComplete="off"
                      dir="ltr"
                      maxLength={12}
                      value={inn}
                      onChange={(event) => setInn(event.target.value.replace(/\D/g, ""))}
                      placeholder="500100732259"
                      className="h-11"
                    />
                  </div>
                  {localError === null ? null : (
                    <p role="alert" className="text-destructive text-sm">
                      {localError}
                    </p>
                  )}
                  {refusal === null ? null : <ProblemMessage refusal={refusal} />}
                  <Button size="lg" className="h-11" disabled={pending || !INN.test(inn.trim())} onClick={findCompany}>
                    {pending ? <Spinner data-icon="inline-start" /> : null}
                    {pending ? t("company.searching") : t("company.find")}
                  </Button>
                  <Button variant="ghost" onClick={() => setStep("role")}>
                    <ChevronLeft data-icon="inline-start" className="rtl:-scale-x-100" />
                    {t("company.back")}
                  </Button>
                </>
              ) : (
                <>
                  <div className="flex items-center gap-2 text-emerald-600 text-sm">
                    <Check className="size-4" aria-hidden="true" />
                    {t("company.found")}
                  </div>
                  <CompanyFacts company={company} />
                  <Button size="lg" className="h-11" onClick={() => setStep("details")}>
                    {t("company.next")}
                  </Button>
                  <Button
                    variant="ghost"
                    onClick={() => {
                      setCompany(null);
                      setInn("");
                    }}
                  >
                    <ChevronLeft data-icon="inline-start" className="rtl:-scale-x-100" />
                    {t("company.change")}
                  </Button>
                </>
              )}
            </div>
          ) : null}

          {step === "details" ? (
            <div className="flex flex-col gap-4">
              {company === null ? null : <CompanyFacts company={company} compact />}
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="registration-name">{t("details.fullName")}</Label>
                <Input
                  id="registration-name"
                  autoComplete="name"
                  value={details.fullName}
                  onChange={(event) => setDetails({ ...details, fullName: event.target.value })}
                  placeholder={t("details.fullNamePlaceholder")}
                  className="h-11"
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="registration-email">{t("details.email")}</Label>
                <Input
                  id="registration-email"
                  type="email"
                  inputMode="email"
                  autoComplete="email"
                  dir="ltr"
                  value={details.email}
                  onChange={(event) => setDetails({ ...details, email: event.target.value })}
                  placeholder={t("details.emailPlaceholder")}
                  className="h-11"
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="registration-password">{t("details.password")}</Label>
                <Input
                  id="registration-password"
                  type="password"
                  autoComplete="new-password"
                  value={details.password}
                  onChange={(event) => setDetails({ ...details, password: event.target.value })}
                  placeholder={t("details.passwordPlaceholder")}
                  className="h-11"
                />
                <PasswordStrength password={details.password} />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="registration-phone">{t("details.phone")}</Label>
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
                  className={cn(inputClassName, "h-11")}
                />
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
              <ConsentChecks
                id="registration-consents"
                value={details.consents}
                crossBorder={needsCrossBorderConsent(details.country)}
                onChange={(consents) => setDetails({ ...details, consents })}
              />
              {siteKey === null ? null : <Captcha key={captchaRound} onToken={setCaptchaToken} />}
              {localError === null ? null : (
                <p role="alert" className="text-destructive text-sm">
                  {localError}
                </p>
              )}
              {refusal === null ? null : <ProblemMessage refusal={refusal} />}
              <Button
                size="lg"
                className="h-11"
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
              </Button>
              <Button variant="ghost" onClick={() => setStep("company")}>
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
            <div className="flex flex-col gap-4">
              {paymentFailed ? (
                <p role="alert" className="text-destructive text-sm">
                  {t("payment.failed")}
                </p>
              ) : null}
              <div className="rounded-xl border bg-muted/30 px-4 py-4">
                <p className="font-medium">{t("payment.amount")}</p>
                <p className="mt-1 text-muted-foreground text-sm">{t("payment.hint")}</p>
              </div>
              {refusal === null ? null : <ProblemMessage refusal={refusal} />}
              <Button size="lg" className="h-11" disabled={pending || accountId === null} onClick={pay}>
                {pending ? <Spinner data-icon="inline-start" /> : null}
                {payLabel}
              </Button>
              <Button variant="link" className="mx-auto" onClick={() => router.replace("/app/login")}>
                {t("payment.backToLogin")}
              </Button>
            </div>
          ) : null}

          {step === "checking" ? (
            <div className="flex flex-col items-center gap-4 py-4">
              {slow ? (
                <>
                  <p aria-live="polite" className="text-center text-muted-foreground text-sm">
                    {t("paid.slow")}
                  </p>
                  <Button onClick={() => window.location.reload()}>{t("paid.refresh")}</Button>
                </>
              ) : (
                <>
                  <Spinner className="size-8" />
                  <p aria-live="polite" className="text-center text-muted-foreground text-sm">
                    {t("paid.description")}
                  </p>
                </>
              )}
            </div>
          ) : null}

          {step === "role" ? (
            <p className="mt-6 text-center text-muted-foreground text-sm">
              {t("login")}{" "}
              <Link href="/app/login" className="font-medium text-foreground underline-offset-4 hover:underline">
                {t("loginAction")}
              </Link>
            </p>
          ) : null}
        </Card>
      </section>
    </main>
  );
}

const STEP_NUMBERS: Record<Step, number> = {
  role: 1,
  company: 2,
  details: 3,
  code: 4,
  payment: 5,
  checking: 5,
};

type Translate = ReturnType<typeof useTranslations<"identityRegister">>;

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

function descriptionOf(step: Step, email: string, t: Translate): string {
  switch (step) {
    case "checking":
      return t("paid.description");
    case "payment":
      return t("payment.description");
    case "code":
      return t("code.description", { email });
    case "details":
      return t("details.hint");
    case "company":
      return "";
    default:
      return "";
  }
}

function paymentLabel(pending: boolean, hasUrl: boolean, t: Translate): string {
  if (pending) return t("payment.paying");
  return hasUrl ? t("payment.continue") : t("payment.pay");
}

function CompanyFacts({ company, compact = false }: { company: CompanyLookupAnswer; compact?: boolean }) {
  const t = useTranslations("identityRegister");
  const individual = company.inn.length === 12;
  const registry = individual ? "fields.ogrnip" : "fields.ogrn";
  const rows = [
    ["fields.name", company.name],
    ["fields.legalName", company.legal_name],
    ["fields.kpp", company.kpp],
    [registry, company.ogrn],
    ["fields.address", company.address],
    ...(individual ? [] : [["fields.contact", company.contact_name] as const]),
  ] as const;
  return (
    <dl
      className={cn(
        "grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 rounded-xl border bg-muted/30 px-4 py-3 text-sm",
        compact && "text-xs",
      )}
    >
      <dt className="text-muted-foreground">{t("company.inn")}</dt>
      <dd dir="ltr" className="font-medium">
        {company.inn}
      </dd>
      {rows
        .filter(([, value]) => value.trim().length > 0)
        .map(([key, value]) => (
          <div key={key} className="contents">
            <dt className="text-muted-foreground">{t(key)}</dt>
            <dd>{value}</dd>
          </div>
        ))}
    </dl>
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
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (code.length === CODE_LENGTH) confirm(code);
      }}
    >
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
              <InputOTPSlot key={slot} index={slot} className="size-12 text-lg" />
            ))}
          </InputOTPGroup>
        </InputOTP>
      </div>
      {refusal === null ? null : <ProblemMessage refusal={refusal} />}
      <Button type="submit" size="lg" className="h-11" disabled={pending || code.length !== CODE_LENGTH}>
        {pending ? <Spinner data-icon="inline-start" /> : null}
        {t("code.submit")}
      </Button>
      <div className="flex flex-col items-center gap-1 text-sm">
        <Button type="button" variant="link" className="px-0" onClick={onBack}>
          {t("code.back")}
        </Button>
        {resendIn > 0 ? (
          <span className="text-muted-foreground">{t("code.resendIn", { time: `${resendIn} с` })}</span>
        ) : (
          <Button type="button" variant="link" className="px-0" disabled={pending} onClick={resend}>
            {t("code.resend")}
          </Button>
        )}
      </div>
    </form>
  );
}
