import type { ReactNode } from "react";

import { Check } from "lucide-react";
import { useTranslations } from "use-intl";

import { Label } from "@/components/ui/label";

import type { Refusal } from "../model/outcome";
import type { CompanyLookupAnswer } from "../model/registration-requests";
import { ProblemMessage } from "./problem-message";
import type { Translate } from "./register-step-meta";

export function Field({ id, label, children }: { id: string; label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={id} className="font-medium text-[10px] text-muted-foreground uppercase tracking-[0.2em]">
        {label}
      </Label>
      {children}
    </div>
  );
}

export function InlineError({ children }: { children: ReactNode }) {
  return (
    <p
      role="alert"
      className="rounded-xl border border-destructive/20 bg-destructive/5 px-3 py-2 text-destructive text-sm"
    >
      {children}
    </p>
  );
}

export function ErrorPanel({ refusal }: { refusal: Refusal }) {
  return (
    <div className="rounded-xl border border-destructive/20 bg-destructive/5 px-4 py-3">
      <ProblemMessage refusal={refusal} />
    </div>
  );
}

export function CompanyDossier({ company, t }: { company: CompanyLookupAnswer; t: Translate }) {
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

export function CompanyChip({ company, t }: { company: CompanyLookupAnswer; t: Translate }) {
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

export function LeaveActions({ leaving, onLeave }: { leaving: boolean; onLeave: (to: string) => void }) {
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
