import type { LoaderFunctionArgs } from "react-router";

import { startSession } from "@/features/identity/model/session";
import { ensureToolModules } from "@/features/settings/model/modules-store";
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
  const pathname = new URL(request.url).pathname;
  const locale = resolveLocale(pathname);
  await loadCatalogue(locale);
  // The tool switches guard the routes below, so they are read before the first panel page renders.
  if (pathname.startsWith("/app") || pathname.startsWith("/store")) {
    const me = await startSession().catch(() => null);
    if (me !== null) await ensureToolModules(pathname.startsWith("/store") ? "store" : "dashboard");
  }
  return { locale };
}

export const revalidateRoot = () => true;
