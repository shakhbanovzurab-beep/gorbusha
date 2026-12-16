"use client";

import { cn } from "cn";
import { IMaskInput } from "react-imask";

import { inputClassName } from "@/components/ui/input";

import { PHONE_MASK } from "../../domain/phone";

/** Номер телефона с той же маской, что была в форме регистрации; пустая маска сохраняется как пустая строка. */
export function PhoneInput({
  id,
  value,
  onChange,
  className,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  className?: string;
}) {
  return (
    <IMaskInput
      id={id}
      type="tel"
      inputMode="tel"
      autoComplete="tel"
      dir="ltr"
      mask={PHONE_MASK}
      lazy={false}
      placeholderChar="_"
      value={value}
      onAccept={(next, mask, event) => {
        if (!event) return;
        onChange(mask.unmaskedValue ? next : "");
      }}
      className={cn(inputClassName, className)}
    />
  );
}
