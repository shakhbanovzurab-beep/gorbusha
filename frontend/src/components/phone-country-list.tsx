"use client";

import { useState } from "react";

import type { CountryCode } from "libphonenumber-js";
import { useLocale, useTranslations } from "use-intl";

import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { matchCountries, phoneCountries } from "@/lib/phone";

/** Страны с флагом и телефонным кодом; ищет по названию на языке интерфейса, буквенному и телефонному коду. */
export function PhoneCountryList({
  chosen,
  onChoose,
}: {
  chosen: CountryCode;
  onChoose: (country: CountryCode) => void;
}) {
  const t = useTranslations("common");
  const locale = useLocale();
  const [query, setQuery] = useState("");
  const countries = matchCountries(phoneCountries(locale), query);

  return (
    <Command shouldFilter={false}>
      <CommandInput placeholder={t("phone.countrySearch")} value={query} onValueChange={setQuery} />
      <CommandList className="max-h-72">
        <CommandEmpty>{t("phone.countryNoMatch")}</CommandEmpty>
        <CommandGroup>
          {countries.map((country) => (
            <CommandItem
              key={country.code}
              value={country.code}
              data-checked={country.code === chosen}
              onSelect={() => onChoose(country.code)}
            >
              <span aria-hidden="true">{country.flag}</span>
              <span className="min-w-0 flex-1 truncate">{country.name}</span>
              <span dir="ltr" className="shrink-0 text-muted-foreground text-xs tabular-nums">
                +{country.calling}
              </span>
            </CommandItem>
          ))}
        </CommandGroup>
      </CommandList>
    </Command>
  );
}
