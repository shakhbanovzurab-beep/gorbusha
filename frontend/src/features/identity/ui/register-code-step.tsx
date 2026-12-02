import { useEffect, useState, useTransition } from "react";

import { ArrowRight, Mail } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { InputOTP, InputOTPGroup, InputOTPSlot } from "@/components/ui/input-otp";
import { Spinner } from "@/components/ui/spinner";

import { attempt, type Refusal } from "../model/outcome";
import { resendRegistration, verifyRegistration } from "../model/registration-requests";
import { CODE_LENGTH } from "../model/registration-state";
import { signedIn } from "../model/session";
import { ErrorPanel } from "./register-parts";

const CODE_SLOTS = [0, 1, 2, 3, 4, 5] as const;

export function CodeStep({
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
