"use client";

import { lazy, Suspense } from "react";

import { Input } from "@/components/ui/input";

// Поле с выбором страны несёт метаданные libphonenumber-js: грузится отдельно, только там, где есть телефон.
const PhoneField = lazy(() => import("@/components/phone-field").then((module) => ({ default: module.PhoneField })));

type PhoneInputProps = {
  id: string;
  value: string;
  onChange: (value: string) => void;
  className?: string;
};

/**
 * Телефон любой страны (см. `PhoneField`). Пока поле грузится, на его месте — неактивное поле с тем же номером,
 * той же высоты: форма не прыгает.
 */
export function PhoneInput(props: PhoneInputProps) {
  return (
    <Suspense
      fallback={<Input id={props.id} value={props.value} readOnly disabled dir="ltr" className={props.className} />}
    >
      <PhoneField {...props} />
    </Suspense>
  );
}
