"use client";

import { PREFERENCE_REGISTRY, type PreferenceKey, type PreferenceValueMap } from "../domain/registry";

/** Ставит настройку раскладки на <html>: CSS панели читает её по атрибуту. */
export function applyPreference<K extends PreferenceKey>(key: K, value: PreferenceValueMap[K]): void {
  document.documentElement.setAttribute(PREFERENCE_REGISTRY[key].attribute, value);
}
