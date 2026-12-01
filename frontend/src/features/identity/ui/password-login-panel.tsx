"use client";

import { useState } from "react";

import { Eye, EyeOff } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Spinner } from "@/components/ui/spinner";
import { Link, useRouter } from "@/lib/navigation";

import { DEMO_LOGINS } from "../domain/demo-logins";
import { isValidEmail } from "../domain/email";
import type { Refusal } from "../model/outcome";
import { signInPortal } from "../model/portal-session";
import { AuthHeading } from "./auth-heading";
import { ProblemMessage } from "./problem-message";

/** Одна точка входа экосистемы: почта и пароль; роль сервер сообщает после проверки. */
export function PasswordLoginPanel({ next }: { next: string | null }) {
  const t = useTranslations("identity");
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [visible, setVisible] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const [pending, setPending] = useState(false);

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setLocalError(null);
    setRefusal(null);
    const address = email.trim();
    if (!isValidEmail(address)) {
      setLocalError(t("problems.invalid_email"));
      return;
    }
    if (password.length === 0) {
      setLocalError(t("signIn.passwordRequired"));
      return;
    }
    setPending(true);
    void signInPortal(address, password, next).then((outcome) => {
      setPending(false);
      if (outcome.kind === "done") {
        router.replace(outcome.value);
        return;
      }
      setRefusal(outcome);
    });
  };

  return (
    <>
      <AuthHeading title={t("signIn.title")} />
      <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="login-email">{t("signIn.email")}</Label>
          <Input
            id="login-email"
            name="email"
            type="email"
            autoComplete="email"
            inputMode="email"
            dir="ltr"
            required
            autoFocus
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder={t("signIn.emailPlaceholder")}
            aria-invalid={localError !== null}
            className="h-11"
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="login-password">{t("signIn.password")}</Label>
          <div className="relative">
            <Input
              id="login-password"
              name="password"
              type={visible ? "text" : "password"}
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder={t("signIn.passwordPlaceholder")}
              aria-invalid={localError !== null}
              className="h-11 pe-11"
            />
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              className="absolute end-1 top-1/2 -translate-y-1/2"
              aria-label={visible ? t("signIn.hidePassword") : t("signIn.showPassword")}
              aria-pressed={visible}
              onClick={() => setVisible(!visible)}
            >
              {visible ? <EyeOff /> : <Eye />}
            </Button>
          </div>
        </div>

        {localError ? (
          <p role="alert" className="text-destructive text-sm">
            {localError}
          </p>
        ) : null}
        {refusal ? <ProblemMessage refusal={refusal} /> : null}

        <Button type="submit" size="lg" className="h-11" disabled={pending}>
          {pending ? <Spinner data-icon="inline-start" /> : null}
          {t("signIn.submit")}
        </Button>
        <Link
          href="/app/login/forgot"
          className="mx-auto rounded text-center font-medium text-sm underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-ring"
        >
          {t("signIn.forgot")}
        </Link>
      </form>

      <p className="mt-4 text-balance text-center text-muted-foreground text-sm">
        {t("signIn.noAccount")}{" "}
        <Link
          href="/app/register"
          className="rounded font-medium text-foreground underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-ring"
        >
          {t("signIn.register")}
        </Link>
      </p>

      {import.meta.env.DEV ? (
        <details className="mt-4 rounded-lg border bg-muted/30 p-3 text-xs">
          <summary className="cursor-pointer font-medium text-muted-foreground">{t("signIn.demoTitle")}</summary>
          <ul className="mt-2 flex flex-col gap-1.5">
            {DEMO_LOGINS.map((account) => (
              <li key={account.email} className="flex items-center justify-between gap-2">
                <span className="min-w-0 truncate">
                  <span dir="ltr">{account.email}</span>
                  <span className="text-muted-foreground"> · {account.password}</span>
                </span>
                <Button
                  type="button"
                  variant="outline"
                  size="xs"
                  onClick={() => {
                    setEmail(account.email);
                    setPassword(account.password);
                  }}
                >
                  {t("signIn.demoFill")}
                </Button>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </>
  );
}
