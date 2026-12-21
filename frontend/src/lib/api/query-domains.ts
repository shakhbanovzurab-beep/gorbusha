/*
 * Кеш запросов TanStack Query и домены данных. Запрос относит себя к доменам через `meta: { domains }`; изменение
 * домена делает такие запросы устаревшими, а показанные перечитывает на месте: старые данные остаются на экране до
 * прихода новых, поэтому фильтры, прокрутка и открытые окна не сбрасываются. Вернулся человек на вкладку —
 * перечитываются показанные устаревшие запросы с доменами.
 */

import type { Query, QueryClient } from "@tanstack/react-query";

import { onDomainsChanged } from "@/lib/resource-domains";

declare module "@tanstack/react-query" {
  interface Register {
    queryMeta: { readonly domains?: readonly string[] };
  }
}

/** Мета запроса, который перечитывается при изменении этих доменов. */
export const liveDomains = (...domains: string[]) => ({ domains }) as const;

const domainsOf = (query: Query) => query.meta?.domains ?? [];

/** Подключить кеш запросов к изменениям доменов и к возвращению на вкладку; возвращает отключение. */
export function bridgeQueryDomains(client: QueryClient): () => void {
  const stopChanges = onDomainsChanged(({ domains, origin, since }) => {
    const changed = new Set(domains);
    void client.invalidateQueries(
      {
        refetchType: "active",
        // Свою запись экран обычно уже перечитал сам: запрос, обновлённый после неё, второй раз не идёт.
        predicate: (query) =>
          domainsOf(query).some((domain) => changed.has(domain)) &&
          (origin === "remote" || query.state.dataUpdatedAt < since),
      },
      // Внешнее изменение перезапускает начатое чтение: его ответ мог уйти раньше изменения.
      { cancelRefetch: origin === "remote" },
    );
  });

  const onVisible = () => {
    if (document.visibilityState !== "visible") return;
    void client.refetchQueries(
      { type: "active", stale: true, predicate: (query) => domainsOf(query).length > 0 },
      { cancelRefetch: false },
    );
  };
  document.addEventListener("visibilitychange", onVisible);

  return () => {
    stopChanges();
    document.removeEventListener("visibilitychange", onVisible);
  };
}
