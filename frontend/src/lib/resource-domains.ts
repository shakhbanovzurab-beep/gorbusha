/*
 * Ресурсы по домену данных (`tasks`, `notes`, `files` — имена доменов сервера). Когда данные домена меняет не этот
 * экран — например, Leo выполнил одобренное действие и назвал, что оно изменило, — показанные ресурсы домена
 * перечитываются; непоказанные перечитаются сами, когда их покажут. Вернулся человек на вкладку — перечитываются
 * все показанные: пока её не было видно, данные могли изменить на другом устройстве, в другой вкладке или в фоне.
 *
 * Источник изменения различается. `local` — запись, сделанная в этой вкладке: экран, который её сделал, уже показал
 * результат сам, поэтому ресурсы и слушатели экранов её не перечитывают, а наблюдатели (кеш запросов) помечают
 * затронутое устаревшим. `remote` — изменение пришло извне вкладки: от Leo, из другой вкладки или с сервера.
 */

/** Откуда пришло изменение: из записи этой вкладки или извне её. */
export type ChangeOrigin = "local" | "remote";

/** Пачка изменений: какие домены, откуда и с какого момента (мс эпохи) данные домена могли устареть. */
export interface DomainChange {
  readonly domains: readonly string[];
  readonly origin: ChangeOrigin;
  readonly since: number;
}

interface Watchable {
  refreshIfWatched(): Promise<void>;
}

const domains = new Map<string, Set<Watchable>>();
const listeners = new Map<string, Set<(origin: ChangeOrigin) => void>>();
const observers = new Set<(change: DomainChange) => void>();

/** Отнести ресурс к домену данных; возвращает тот же ресурс. */
export function inDomain<R extends Watchable>(domain: string, resource: R): R {
  const known = domains.get(domain);
  if (known) known.add(resource);
  else domains.set(domain, new Set([resource]));
  return resource;
}

/** Слушать изменения домена данных; слушатель узнаёт источник изменения. Возвращает отписку. */
export function onDomainChange(domain: string, listener: (origin: ChangeOrigin) => void): () => void {
  const known = listeners.get(domain) ?? new Set<(origin: ChangeOrigin) => void>();
  listeners.set(domain, known);
  known.add(listener);
  return () => {
    known.delete(listener);
    if (known.size === 0) listeners.delete(domain);
  };
}

/** Наблюдать все изменения доменов разом (так кеш запросов узнаёт, что устарело). Возвращает отписку. */
export function onDomainsChanged(observer: (change: DomainChange) => void): () => void {
  observers.add(observer);
  return () => observers.delete(observer);
}

/**
 * Сообщить, что домены изменились. Внешнее изменение перечитывает показанные ресурсы этих доменов; слушатели и
 * наблюдатели узнают о любом. Незнакомый домен ничего не перечитывает.
 */
export function refreshDomains(changed: readonly string[], origin: ChangeOrigin = "remote", since = Date.now()) {
  const unique = [...new Set(changed)];
  if (unique.length === 0) return;
  for (const domain of unique) {
    if (origin === "remote") for (const resource of domains.get(domain) ?? []) void resource.refreshIfWatched();
    for (const listener of listeners.get(domain) ?? []) listener(origin);
  }
  for (const observer of observers) observer({ domains: unique, origin, since });
}

/** Перечитать все показанные ресурсы всех доменов. */
export function refreshWatched() {
  const resources = new Set([...domains.values()].flatMap((known) => [...known]));
  for (const resource of resources) void resource.refreshIfWatched();
}

/** Перечитывать показанные ресурсы, когда вкладка снова видна; возвращает отписку. */
export function refreshOnReturn() {
  const onVisible = () => {
    if (document.visibilityState === "visible") refreshWatched();
  };
  document.addEventListener("visibilitychange", onVisible);
  return () => document.removeEventListener("visibilitychange", onVisible);
}
