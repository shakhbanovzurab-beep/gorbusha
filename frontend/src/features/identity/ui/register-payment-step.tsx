import { ArrowUpRight, ShieldCheck } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";

import type { Refusal } from "../model/outcome";
import { ErrorPanel, InlineError, LeaveActions } from "./register-parts";
import { paymentLabel, type Translate } from "./register-step-meta";

export function PaymentStep({
  paymentFailed,
  refusal,
  pending,
  accountId,
  hasPaymentUrl,
  leaving,
  onPay,
  onLeave,
  t,
}: {
  paymentFailed: boolean;
  refusal: Refusal | null;
  pending: boolean;
  accountId: string | null;
  hasPaymentUrl: boolean;
  leaving: boolean;
  onPay: () => void;
  onLeave: (to: string) => void;
  t: Translate;
}) {
  return (
    <div className="mt-8 flex flex-col gap-5">
      {paymentFailed ? <InlineError>{t("payment.failed")}</InlineError> : null}
      <div className="relative overflow-hidden rounded-[2rem] bg-foreground p-7 text-background">
        <div aria-hidden="true" className="absolute -end-12 -top-12 size-44 rounded-full bg-background/10 blur-3xl" />
        <div className="relative flex items-center justify-between gap-4">
          <span className="text-[10px] text-background/45 uppercase tracking-[0.3em]">{t("payment.title")}</span>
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
        <p className="relative mt-5 max-w-xs text-background/55 text-sm leading-relaxed">{t("payment.description")}</p>
        <div className="relative mt-6 flex items-center gap-2 border-background/10 border-t pt-4 text-background/60 text-xs">
          <ShieldCheck className="size-4" aria-hidden="true" />
          {t("payment.includes")}
        </div>
      </div>
      <p className="text-muted-foreground text-xs leading-relaxed">{t("payment.hint")}</p>
      {refusal === null ? null : <ErrorPanel refusal={refusal} />}
      <Button size="lg" className="h-12 rounded-full text-sm" disabled={pending || accountId === null} onClick={onPay}>
        {pending ? <Spinner data-icon="inline-start" /> : null}
        {paymentLabel(pending, hasPaymentUrl, t)}
        {pending ? null : <ArrowUpRight data-icon="inline-end" className="size-4 rtl:-scale-x-100" />}
      </Button>
      <LeaveActions leaving={leaving} onLeave={onLeave} />
    </div>
  );
}
