"use client";

import { useRef, useState } from "react";

import type { CountryCode } from "libphonenumber-js";
import { ChevronDown } from "lucide-react";
import { useLocale, useTranslations } from "use-intl";

import { PhoneCountryList } from "@/components/phone-country-list";
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from "@/components/ui/input-group";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  callingCodeFor,
  countryForCode,
  DEFAULT_COUNTRY,
  formatNational,
  isPhoneComplete,
  joinPhone,
  nationalDigits,
  nationalLimit,
  phoneCountries,
  splitPhone,
} from "@/lib/phone";

/**
 * Телефон любой страны: код выбирается слева (по умолчанию Россия +7), номер форматируется по правилам страны.
 * Значение — «+код номер», например «+7 (999) 123-45-67» или «+375 29 123 45 67»; пустой номер — пустая строка.
 */
export function PhoneField({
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
  const t = useTranslations("common");
  const locale = useLocale();
  const input = useRef<HTMLInputElement>(null);
  const [chosen, setChosen] = useState<CountryCode>(DEFAULT_COUNTRY);
  const [open, setOpen] = useState(false);
  const [left, setLeft] = useState(false);
  const parts = splitPhone(value);
  // Страну задаёт сохранённый номер; выбранная вручную держится, пока у неё тот же код (+7 — Россия и Казахстан).
  const country = parts ? countryForCode(parts, chosen) : chosen;
  const current = phoneCountries(locale).find((item) => item.code === country);
  const calling = callingCodeFor(country);
  const national = parts?.calling === calling ? parts.national : "";

  const type = (text: string) => {
    // Номер вставили целиком, с кодом страны: страна берётся из него.
    const pasted = text.trim().startsWith("+") ? splitPhone(text) : null;
    if (pasted) {
      onChange(joinPhone(pasted.calling, nationalDigits(pasted.calling, pasted.national)));
      return;
    }
    onChange(joinPhone(calling, nationalDigits(calling, text)));
  };

  const choose = (next: CountryCode) => {
    setChosen(next);
    setOpen(false);
    const nextCalling = callingCodeFor(next);
    onChange(joinPhone(nextCalling, national.slice(0, nationalLimit(nextCalling))));
  };

  return (
    <InputGroup className={className}>
      <InputGroupAddon>
        <Popover open={open} onOpenChange={setOpen} modal>
          <PopoverTrigger asChild>
            <InputGroupButton
              aria-label={t("phone.country", { country: current?.name ?? country })}
              aria-expanded={open}
              className="font-normal"
            >
              <span aria-hidden="true">{current?.flag}</span>
              <span dir="ltr" className="tabular-nums">
                +{calling}
              </span>
              <ChevronDown aria-hidden="true" className="opacity-50" />
            </InputGroupButton>
          </PopoverTrigger>
          <PopoverContent
            align="start"
            className="w-[min(20rem,calc(100vw-2rem))] p-0"
            onCloseAutoFocus={(event) => {
              // После выбора страны сразу набирают номер.
              event.preventDefault();
              input.current?.focus();
            }}
          >
            <PhoneCountryList chosen={country} onChoose={choose} />
          </PopoverContent>
        </Popover>
      </InputGroupAddon>
      <InputGroupInput
        ref={input}
        id={id}
        type="tel"
        inputMode="tel"
        autoComplete="tel"
        dir="ltr"
        value={formatNational(calling, national)}
        aria-invalid={left && !isPhoneComplete(value)}
        onChange={(event) => type(event.target.value)}
        onFocus={() => setLeft(false)}
        onBlur={() => setLeft(true)}
      />
    </InputGroup>
  );
}
