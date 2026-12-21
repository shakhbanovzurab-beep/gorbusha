import {
  type CountryCode,
  formatIncompletePhoneNumber,
  getCountries,
  getCountryCallingCode,
  isPossiblePhoneNumber,
  parsePhoneNumberFromString,
} from "libphonenumber-js";

export type { CountryCode };

/** Страна поля, пока номер пуст: большинство магазинов и поставщиков — из России. */
export const DEFAULT_COUNTRY: CountryCode = "RU";

/** Номер, разобранный на код страны и национальную часть, — только цифры. */
export type PhoneParts = { calling: string; national: string };

export type PhoneCountry = { code: CountryCode; calling: string; name: string; flag: string };

// E.164: не больше 15 цифр вместе с кодом страны.
const MAX_DIGITS = 15;
// Россия и Казахстан (+7) остаются в привычном виде +7 (999) 123-45-67: так сохранены прежние номера.
const SEVEN = "7";
const SEVEN_TEMPLATE = "(xxx) xxx-xx-xx";
const SEVEN_DIGITS = 10;
const NON_DIGITS = /\D/g;

// Коды, общие для нескольких стран, где главная страна — не первая по алфавиту. Нужны только для неполного
// номера: страну полного номера определяет сама библиотека (+7 701… — Казахстан, +7 999… — Россия).
const MAIN_COUNTRY: Readonly<Record<string, CountryCode>> = {
  "1": "US",
  "7": "RU",
  "212": "MA",
  "358": "FI",
  "590": "GP",
  "599": "CW",
};

let countriesByCode: ReadonlyMap<string, readonly CountryCode[]> | null = null;

function countriesOf(calling: string): readonly CountryCode[] {
  if (!countriesByCode) {
    const grouped = new Map<string, CountryCode[]>();
    for (const country of getCountries()) {
      const code = getCountryCallingCode(country);
      grouped.set(code, [...(grouped.get(code) ?? []), country]);
    }
    countriesByCode = grouped;
  }
  return countriesByCode.get(calling) ?? [];
}

// Коды стран E.164 не продолжают друг друга, поэтому первый совпавший префикс — единственный.
function callingCodeOf(digits: string): string | null {
  for (let length = 1; length <= 3; length += 1) {
    const code = digits.slice(0, length);
    if (code.length === length && countriesOf(code).length > 0) return code;
  }
  return null;
}

/** Сохранённый номер по частям; null — пустая строка или номер без известного кода страны. */
export function splitPhone(value: string): PhoneParts | null {
  const digits = value.replace(NON_DIGITS, "");
  const calling = callingCodeOf(digits);
  return calling === null ? null : { calling, national: digits.slice(calling.length) };
}

/** Телефонный код страны: «7» для России, «375» для Беларуси. */
export function callingCodeFor(country: CountryCode): string {
  return getCountryCallingCode(country);
}

/** Страна номера: выбранная, если код её; иначе страна по самому номеру или главная страна кода. */
export function countryForCode({ calling, national }: PhoneParts, chosen: CountryCode): CountryCode {
  if (getCountryCallingCode(chosen) === calling) return chosen;
  const detected = parsePhoneNumberFromString(`+${calling}${national}`)?.country;
  return detected ?? MAIN_COUNTRY[calling] ?? countriesOf(calling)[0] ?? chosen;
}

/** Сколько цифр помещается после кода страны. */
export function nationalLimit(calling: string): number {
  return calling === SEVEN ? SEVEN_DIGITS : MAX_DIGITS - calling.length;
}

/**
 * Цифры, набранные или вставленные после кода страны. Привычные «8 999…» и «7 999…» для +7 теряют
 * первую цифру: это код страны, а не часть номера.
 */
export function nationalDigits(calling: string, text: string): string {
  let digits = text.replace(NON_DIGITS, "");
  if (calling === SEVEN && digits.length > SEVEN_DIGITS && (digits.startsWith("8") || digits.startsWith("7"))) {
    digits = digits.slice(1);
  }
  return digits.slice(0, nationalLimit(calling));
}

function fillTemplate(template: string, digits: string): string {
  let shown = "";
  let next = 0;
  for (const char of template) {
    if (next >= digits.length) break;
    if (char === "x") {
      shown += digits[next];
      next += 1;
    } else {
      shown += char;
    }
  }
  return shown;
}

/** Национальная часть так, как её показывает поле: по правилам страны, без кода. */
export function formatNational(calling: string, national: string): string {
  if (calling === SEVEN) return fillTemplate(SEVEN_TEMPLATE, national);
  const prefix = `+${calling}`;
  return formatIncompletePhoneNumber(`${prefix}${national}`).slice(prefix.length).trimStart();
}

/** Номер для сохранения: «+код национальная часть»; без цифр номера — пустая строка. */
export function joinPhone(calling: string, national: string): string {
  return national ? `+${calling} ${formatNational(calling, national)}` : "";
}

/** Длина номера допустима для страны его кода; пустой номер не проверяется. */
export function isPhoneComplete(value: string): boolean {
  return value === "" || isPossiblePhoneNumber(value);
}

const regionalIndicatorA = 0x1f1e6;

function flagOf(code: CountryCode): string {
  return String.fromCodePoint(...[...code].map((letter) => regionalIndicatorA + letter.charCodeAt(0) - 65));
}

const countriesByLocale = new Map<string, readonly PhoneCountry[]>();

/** Все страны с кодами, названия — на языке интерфейса, по алфавиту. */
export function phoneCountries(locale: string): readonly PhoneCountry[] {
  const cached = countriesByLocale.get(locale);
  if (cached) return cached;
  const names = new Intl.DisplayNames([locale], { type: "region" });
  const countries = getCountries()
    .map((code) => ({ code, calling: getCountryCallingCode(code), name: names.of(code) ?? code, flag: flagOf(code) }))
    .sort((left, right) => left.name.localeCompare(right.name, locale));
  countriesByLocale.set(locale, countries);
  return countries;
}

/** Поиск страны по названию, буквенному коду или телефонному коду («+375», «375»). */
export function matchCountries(countries: readonly PhoneCountry[], query: string): readonly PhoneCountry[] {
  const text = query.trim().toLocaleLowerCase();
  if (!text) return countries;
  const digits = text.replace(NON_DIGITS, "");
  if (digits && /^\+?\d+$/.test(text)) return countries.filter((country) => country.calling.startsWith(digits));
  return countries.filter(
    (country) => country.name.toLocaleLowerCase().includes(text) || country.code.toLowerCase() === text,
  );
}
