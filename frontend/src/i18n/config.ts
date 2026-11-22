import type { LanguageCode } from "@/lib/language";

/** Админ-панель написана только по-русски. */
export const ADMIN_LANGUAGE: LanguageCode = "ru";

/** Кабинет выпускается только на русском: переключателя языка нет. */
export const APP_LANGUAGE: LanguageCode = "ru";

/** Принадлежит ли путь админ-панели. */
export const isAdminPath = (pathname: string) => pathname === "/admin" || pathname.startsWith("/admin/");
