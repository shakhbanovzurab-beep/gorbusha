import type { LanguageCode } from "@/lib/language";

import { ADMIN_LANGUAGE, APP_LANGUAGE, isAdminPath } from "./config";

/**
 * Язык страницы: админ-панель и кабинет обе по-русски — выбора языка у человека нет.
 */
export function resolveLocale(pathname: string): LanguageCode {
  return isAdminPath(pathname) ? ADMIN_LANGUAGE : APP_LANGUAGE;
}
