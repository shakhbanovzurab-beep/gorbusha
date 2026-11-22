import type { OfferPlace } from "./contracts";

/** The flag emoji for a two-letter country code: "IN" → 🇮🇳. Empty when the code isn't two Latin letters. */
export function countryFlag(code: string): string {
  const letters = [...code.toUpperCase()];
  if (letters.length !== 2 || !letters.every((letter) => letter >= "A" && letter <= "Z")) return "";
  return String.fromCodePoint(...letters.map((letter) => 0x1f1e6 + letter.charCodeAt(0) - 65));
}

/** A stable key for filters and comparisons: "country:IN", "category:audio", "none". */
export function placeKey(place: OfferPlace | null): string {
  if (!place) return "none";
  return place.kind === "country" ? `country:${place.code}` : `category:${place.category}`;
}

/** What a chip shows before the price: the flag for a country, the supplier's own emoji for a category. */
export function placeEmoji(place: OfferPlace | null): string {
  if (!place) return "";
  return place.kind === "country" ? countryFlag(place.code) : place.emoji;
}
