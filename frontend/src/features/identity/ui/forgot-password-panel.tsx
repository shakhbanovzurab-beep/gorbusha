"use client";

import { useState } from "react";

import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Spinner } from "@/components/ui/spinner";
import { Link } from "@/lib/navigation";

import { isValidEmail } from "../domain/email";
import { LOGIN_PATH } from "../domain/next-path";
import type { Refusal } from "../model/outcome";
import { demoResetFor, requestPortalReset } from "../model/portal-session";
import { AuthHeading } from "./auth-heading";
import { ProblemMessage } from "./problem-message";

const LINK = "text-center font-medium text-sm underline-offset-4 hover:underline";

/** «Забыли пароль»: письмо со ссылкой; ответ не выдаёт, есть ли такой аккаунт. */
export function ForgotPasswordPanel() {
  const t = useTranslations("identityRecovery");
  const problems = useTranslations("identity");
  const [email, setEmail] = useState("");
  const [pending, setPending] = useState(false);
  const [done, setDone] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const [demoToken, setDemoToken] = useState<string | null>(null);

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setLocalError(null);
    setRefusal(null);
    const address = email.trim();
    if (!isValidEmail(address)) {
      setLocalError(problems("problems.invalid_email"));
      return;
    }
    setPending(true);
    void requestPortalReset(address).then(async (outcome) => {
      setPending(false);
      if (outcome.kind === "refused") {
        setRefusal(outcome);
        return;
      }
      setDone(true);
      if (import.meta.env.DEV) {
        const token = await demoResetFor(address);
        if (token) setDemoToken(token);
      }
    });
  };

  if (done) {
    return (
      <>
        <AuthHeading title={t("forgot.title")}>{t("forgot.sent")}</AuthHeading>
        <div className="flex flex-col gap-3">
          {demoToken ? (
            <Button asChild variant="outline">
              <Link href={`/app/login/reset?token=${encodeURIComponent(demoToken)}`}>{t("forgot.demoLink")}</Link>
            </Button>
          ) : null}
          <Link href={LOGIN_PATH} className={LINK}>
            {t("forgot.back")}
          </Link>
        </div>
      </>
    );
  }

  return (
    <>
      <AuthHeading title={t("forgot.title")}>{t("forgot.description")}</AuthHeading>
      <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="forgot-email">{t("forgot.email")}</Label>
          <Input
            id="forgot-email"
            type="email"
            autoComplete="email"
            inputMode="email"
            dir="ltr"
            required
            autoFocus
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            aria-invalid={localError !== null}
            className="h-11"
          />
        </div>
        {localError ? (
          <p role="alert" className="text-destructive text-sm">
            {localError}
          </p>
        ) : null}
        {refusal ? <ProblemMessage refusal={refusal} /> : null}
        <Button type="submit" size="lg" className="h-11" disabled={pending}>
          {pending ? <Spinner data-icon="inline-start" /> : null}
          {t("forgot.submit")}
        </Button>
      </form>
      <Link href={LOGIN_PATH} className={`mt-4 block ${LINK}`}>
        {t("forgot.back")}
      </Link>
    </>
  );
}
