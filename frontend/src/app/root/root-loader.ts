import type { LoaderFunctionArgs } from "react-router";

import { loadCatalogue } from "@/i18n/catalogues";
import { resolveLocale } from "@/i18n/resolve-locale";
import type { LanguageCode } from "@/lib/language";

export interface RootData {
  locale: LanguageCode;
}

/**
 * До отрисовки любой страницы: её язык (кабинет и админка — по-русски) и каталог.
 * Выполняется при каждой навигации; загруженный каталог повторно не скачивается.
 */
export async function rootLoader({ request }: LoaderFunctionArgs): Promise<RootData> {
  const locale = resolveLocale(new URL(request.url).pathname);
  await loadCatalogue(locale);
  return { locale };
}

export const revalidateRoot = () => true;
