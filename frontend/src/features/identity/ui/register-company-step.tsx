import { ArrowRight, ChevronLeft } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";

import type { Refusal } from "../model/outcome";
import type { CompanyLookupAnswer } from "../model/registration-requests";
import { INN } from "../model/registration-state";
import { CompanyDossier, ErrorPanel, Field, InlineError } from "./register-parts";
import type { Translate } from "./register-step-meta";

export function CompanyStep({
  company,
  inn,
  onInn,
  pending,
  localError,
  refusal,
  onFind,
  onNext,
  onChangeCompany,
  onBack,
  t,
}: {
  company: CompanyLookupAnswer | null;
  inn: string;
  onInn: (value: string) => void;
  pending: boolean;
  localError: string | null;
  refusal: Refusal | null;
  onFind: () => void;
  onNext: () => void;
  onChangeCompany: () => void;
  onBack: () => void;
  t: Translate;
}) {
  return (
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
              onChange={(event) => onInn(event.target.value.replace(/\D/g, ""))}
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
            onClick={onFind}
          >
            {pending ? <Spinner data-icon="inline-start" /> : null}
            {pending ? t("company.searching") : t("company.find")}
            {pending ? null : <ArrowRight data-icon="inline-end" className="size-4 rtl:-scale-x-100" />}
          </Button>
          <Button variant="ghost" className="rounded-full text-muted-foreground" onClick={onBack}>
            <ChevronLeft data-icon="inline-start" className="rtl:-scale-x-100" />
            {t("company.back")}
          </Button>
        </div>
      ) : (
        <div className="flex flex-col gap-4">
          <CompanyDossier company={company} t={t} />
          <Button size="lg" className="h-12 rounded-full text-sm" onClick={onNext}>
            {t("company.next")}
            <ArrowRight data-icon="inline-end" className="size-4 rtl:-scale-x-100" />
          </Button>
          <Button variant="ghost" className="rounded-full text-muted-foreground" onClick={onChangeCompany}>
            <ChevronLeft data-icon="inline-start" className="rtl:-scale-x-100" />
            {t("company.change")}
          </Button>
        </div>
      )}
    </div>
  );
}
