import type { Dispatch, SetStateAction } from "react";

import { cn } from "cn";
import { ArrowRight, ChevronLeft } from "lucide-react";
import { IMaskInput } from "react-imask";

import { Button } from "@/components/ui/button";
import { Input, inputClassName } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";

import { type CountryCode, needsCrossBorderConsent } from "../domain/countries";
import { PHONE_MASK } from "../domain/phone";
import type { Refusal } from "../model/outcome";
import type { CompanyLookupAnswer } from "../model/registration-requests";
import type { Details } from "../model/registration-state";
import { Captcha } from "./captcha";
import { ConsentChecks } from "./consent-checks";
import { CountryField } from "./country-field";
import { PasswordStrength } from "./password-strength";
import { CompanyChip, ErrorPanel, Field, InlineError } from "./register-parts";
import type { Translate } from "./register-step-meta";

export function DetailsStep({
  company,
  details,
  setDetails,
  siteKey,
  captchaToken,
  captchaRound,
  onCaptcha,
  localError,
  refusal,
  pending,
  onSubmit,
  onBack,
  t,
}: {
  company: CompanyLookupAnswer | null;
  details: Details;
  setDetails: Dispatch<SetStateAction<Details>>;
  siteKey: string | null;
  captchaToken: string | null;
  captchaRound: number;
  onCaptcha: (token: string | null) => void;
  localError: string | null;
  refusal: Refusal | null;
  pending: boolean;
  onSubmit: () => void;
  onBack: () => void;
  t: Translate;
}) {
  return (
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
        onChange={(country: CountryCode) =>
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

      {siteKey === null ? null : <Captcha key={captchaRound} onToken={onCaptcha} />}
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
        onClick={onSubmit}
      >
        {pending ? <Spinner data-icon="inline-start" /> : null}
        {t("details.submit")}
        {pending ? null : <ArrowRight data-icon="inline-end" className="size-4 rtl:-scale-x-100" />}
      </Button>
      <Button variant="ghost" className="rounded-full text-muted-foreground" onClick={onBack}>
        <ChevronLeft data-icon="inline-start" className="rtl:-scale-x-100" />
        {t("details.back")}
      </Button>
    </div>
  );
}
