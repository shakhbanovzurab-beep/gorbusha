"use client";

import { type FormEvent, useState, useTransition } from "react";

import { FieldGroup } from "@/components/ui/field";

import type { Currency, Plan } from "../domain/contract";
import {
  EMPTY_PLAN,
  type PlanTextKey,
  type PlanValues,
  type PricePeriod,
  planCandidateOf,
  planFieldKey,
  planInputId,
  planValuesOf,
  yearlyHint,
} from "../domain/plan-form-values";
import { planDraftSchema } from "../domain/plan-schema";
import { slugify } from "../domain/slugify";
import { savePlan } from "../model/plan-actions";
import { TextField } from "./form-field";
import { FormFooter } from "./form-footer";
import { errorsByKey, focusFirst, withoutKey } from "./form-helpers";
import { PlanLimitsFields } from "./plan-limits-fields";
import { PriceGrid } from "./price-grid";

/** Creates a plan (`plan` null) or edits one; only name, slug, price and limits are shown. */
export function PlanForm({ plan, onDone }: { plan: Plan | null; onDone: () => void }) {
  const [values, setValues] = useState<PlanValues>(() => (plan ? planValuesOf(plan) : EMPTY_PLAN));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function set<K extends keyof PlanValues>(key: K, value: PlanValues[K]) {
    setValues((current) => {
      const followName = key === "name" && plan === null && current.slug === slugify(current.name);
      return { ...current, [key]: value, ...(followName ? { slug: slugify(String(value)) } : {}) };
    });
    setErrors((current) => withoutKey(current, key));
  }

  function setPrice(period: PricePeriod, currency: Currency, value: string) {
    setValues((current) => ({ ...current, [period]: { ...current[period], [currency]: value } }));
    setErrors((current) => withoutKey(current, `${period}.${currency}`));
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);
    const parsed = planDraftSchema.safeParse(planCandidateOf(values, plan));
    if (!parsed.success) {
      const found = errorsByKey(parsed.error, planFieldKey);
      setErrors(found);
      focusFirst(found, planInputId);
      return;
    }
    startTransition(async () => {
      const failure = await savePlan(plan, { ...planCandidateOf(values, plan), ...parsed.data });
      if (failure === null) onDone();
      else setFormError(failure);
    });
  }

  const text = (key: PlanTextKey) => ({
    id: planInputId(key),
    value: values[key],
    error: errors[key],
    disabled: pending,
    onChange: (event: { target: { value: string } }) => set(key, event.target.value),
  });

  return (
    <form noValidate onSubmit={submit} className="flex min-h-0 flex-col gap-6">
      <FieldGroup className="gap-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Название" autoComplete="off" placeholder="Например, Pro" {...text("name")} />
          <TextField
            label="Slug"
            autoComplete="off"
            spellCheck={false}
            placeholder="pro"
            description="Для ссылок на оплату и приложений Leo."
            {...text("slug")}
            onChange={(event) => set("slug", event.target.value.toLowerCase())}
          />
        </div>
      </FieldGroup>

      <PriceGrid values={values} errors={errors} hint={yearlyHint(values)} disabled={pending} onChange={setPrice} />
      <PlanLimitsFields text={text} />

      <FormFooter error={formError} pending={pending} submitLabel={plan ? "Сохранить" : "Создать тариф"} />
    </form>
  );
}
