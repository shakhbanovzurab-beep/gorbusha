/*
 * Лента изменений данных кабинета. Запись этой вкладки (`announceChanges`) сразу помечает затронутые домены и уходит
 * в другие вкладки того же браузера через BroadcastChannel; изменение извне (`receiveChanges` — другая вкладка,
 * поток сервера) перечитывает показанные данные. Изменения за короткую паузу складываются в одну пачку, чтобы
 * массовая операция давала одно перечитывание, а не по одному на строку. Скрытая вкладка ничего не перечитывает:
 * изменения копятся и применяются разом, когда её снова покажут.
 */

import { type ChangeOrigin, refreshDomains } from "./resource-domains";

/** Пауза, за которую изменения складываются в одну пачку. */
export const COALESCE_MS = 200;

const CHANNEL_NAME = "gorbusha:data-changes";
const MAX_DOMAINS = 32;

/** Канал между вкладками: BroadcastChannel или его двойник в тестах. */
export interface ChangeChannel {
  postMessage(message: unknown): void;
  close(): void;
  onmessage: ((event: MessageEvent) => void) | null;
}

/** Всё, что лента берёт у окружения: так её можно проверить без браузера. */
export interface ChangeFeedEnvironment {
  isVisible(): boolean;
  onVisible(listener: () => void): () => void;
  openChannel(): ChangeChannel | null;
  apply(domains: readonly string[], origin: ChangeOrigin, since: number): void;
  now(): number;
}

interface Batch {
  domains: Set<string>;
  since: number;
}

/** Домены из сообщения другой вкладки; чужое или битое сообщение — пустой список. */
export function domainsOfMessage(message: unknown): string[] {
  if (message === null || typeof message !== "object" || !("domains" in message)) return [];
  const { domains } = message;
  if (!Array.isArray(domains)) return [];
  return domains.filter((item): item is string => typeof item === "string" && item.length > 0).slice(0, MAX_DOMAINS);
}

/** Лента над окружением: локальные и внешние изменения, пачки и отложенное до показа вкладки. */
export function createChangeFeed(environment: ChangeFeedEnvironment) {
  const queued: Record<ChangeOrigin, Batch | null> = { local: null, remote: null };
  let hidden: Batch | null = null;
  let channel: ChangeChannel | null = null;

  const merge = (batch: Batch | null, domains: Iterable<string>, since: number): Batch => {
    const next = batch ?? { domains: new Set<string>(), since };
    for (const domain of domains) next.domains.add(domain);
    next.since = Math.min(next.since, since);
    return next;
  };

  const flush = (origin: ChangeOrigin) => {
    const batch = queued[origin];
    queued[origin] = null;
    if (batch === null || batch.domains.size === 0) return;
    const domains = [...batch.domains];
    if (origin === "local") {
      environment.apply(domains, "local", batch.since);
      channel?.postMessage({ domains });
      return;
    }
    if (environment.isVisible()) environment.apply(domains, "remote", batch.since);
    else hidden = merge(hidden, domains, batch.since);
  };

  const enqueue = (origin: ChangeOrigin, domains: readonly string[]) => {
    if (domains.length === 0) return;
    const fresh = queued[origin] === null;
    queued[origin] = merge(queued[origin], domains, environment.now());
    if (fresh) setTimeout(() => flush(origin), COALESCE_MS);
  };

  const showAgain = () => {
    const batch = hidden;
    hidden = null;
    if (batch !== null) environment.apply([...batch.domains], "remote", batch.since);
  };

  return {
    /** Запись этой вкладки изменила домены. */
    announce: (domains: readonly string[]) => enqueue("local", domains),
    /** Домены изменились извне вкладки: в другой вкладке, у другого человека или на сервере. */
    receive: (domains: readonly string[]) => enqueue("remote", domains),
    /** Подключить канал вкладок и показ вкладки; возвращает отключение. */
    start(): () => void {
      channel = environment.openChannel();
      if (channel !== null) channel.onmessage = (event) => enqueue("remote", domainsOfMessage(event.data));
      const stopVisible = environment.onVisible(showAgain);
      return () => {
        stopVisible();
        channel?.close();
        channel = null;
      };
    },
  };
}

const browserEnvironment: ChangeFeedEnvironment = {
  isVisible: () => typeof document === "undefined" || document.visibilityState === "visible",
  onVisible(listener) {
    const onChange = () => {
      if (document.visibilityState === "visible") listener();
    };
    document.addEventListener("visibilitychange", onChange);
    return () => document.removeEventListener("visibilitychange", onChange);
  },
  openChannel: () => (typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel(CHANNEL_NAME)),
  apply: refreshDomains,
  now: () => Date.now(),
};

const feed = createChangeFeed(browserEnvironment);

/** Запись этой вкладки изменила домены данных. */
export const announceChanges = feed.announce;
/** Домены данных изменились извне этой вкладки. */
export const receiveChanges = feed.receive;
/** Включить ленту для страниц кабинета; возвращает отключение. */
export const startDataChanges = feed.start;
