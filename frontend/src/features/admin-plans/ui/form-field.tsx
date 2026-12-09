"use client";

import type { ComponentProps, ReactNode } from "react";

import { Field } from "@/components/ui/field";
import { FieldDescription, FieldError, FieldLabel } from "@/components/ui/field-text";
import { Input } from "@/components/ui/input";

import { fieldAria } from "./field-aria";

type Wiring = { id: string; label: ReactNode; description?: ReactNode; error?: string };

/** Label, hint and announced error around one control, with ids wired for screen readers. */
export function FormField({ id, label, description, error, children }: Wiring & { children: ReactNode }) {
  return (
    <Field data-invalid={error ? true : undefined}>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      {children}
      {description ? <FieldDescription id={`${id}-description`}>{description}</FieldDescription> : null}
      {error ? <FieldError id={`${id}-error`}>{error}</FieldError> : null}
    </Field>
  );
}

export function TextField({ id, label, description, error, ...input }: Wiring & ComponentProps<typeof Input>) {
  return (
    <FormField id={id} label={label} description={description} error={error}>
      <Input {...input} {...fieldAria(id, description, error)} />
    </FormField>
  );
}
