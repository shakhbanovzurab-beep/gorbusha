import type { OfferPlace } from "./contracts";

const REGION_NAMES = new Intl.DisplayNames(["ru"], { type: "region" });

/** The Russian name of a two-letter country code: "JP" → "Япония". */
export function countryName(code: string): string {
  const normalized = code.trim().toUpperCase();
  if (normalized.length !== 2 || ![...normalized].every((letter) => letter >= "A" && letter <= "Z")) return code;
  try {
    return REGION_NAMES.of(normalized) ?? normalized;
  } catch {
    return normalized;
  }
}

const CHIP_NAMES: Record<string, string> = {
  "👓": "Очки",
  "⌚": "Часы",
  "🎧": "Аудио",
  "🖱": "Мышь",
  "🖊": "Ручка",
};

/** What a supplier's category chip means in words. */
export function chipName(emoji: string): string {
  return CHIP_NAMES[emoji] ?? "Другое";
}

/** A stable key for filters and comparisons: "country:IN", "category:audio", "none". */
export function placeKey(place: OfferPlace | null): string {
  if (!place) return "none";
  return place.kind === "country" ? `country:${place.code}` : `category:${place.category}`;
}
