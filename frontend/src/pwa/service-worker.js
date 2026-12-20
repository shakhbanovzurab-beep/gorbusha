// Service worker Gorbusha: precache оболочки, CacheFirst для хешированных ассетов,
// NetworkOnly для API и офлайн-страница для навигаций без сети. Собирается Workbox
// injectManifest (tooling/pwa.ts); обновление применяется только по кнопке пользователя.
import { ExpirationPlugin } from "workbox-expiration";
import { cleanupOutdatedCaches, matchPrecache, precacheAndRoute } from "workbox-precaching";
import { registerRoute } from "workbox-routing";
import { CacheFirst, NetworkOnly } from "workbox-strategies";

import { installPushHandlers } from "./sw-push.js";

const OFFLINE_URL = "/app/offline.html";
const STATIC_CACHE = "gorbusha-static-v1";
const STATIC_MAX_AGE_SECONDS = 30 * 24 * 60 * 60;
const PRIVATE_PATH = /^\/(?:v1|api|dl|rtc)(?:\/|$)/;
const FETCH_TIMEOUT_MS = 4500;

cleanupOutdatedCaches();
precacheAndRoute(self.__WB_MANIFEST);
installPushHandlers();

// Приватные ответы API и подписанные ссылки никогда не попадают в Cache Storage.
registerRoute(({ url }) => url.origin === self.location.origin && PRIVATE_PATH.test(url.pathname), new NetworkOnly());

// Хешированные файлы сборки неизменны: их можно брать из кеша и обновлять по новому имени.
registerRoute(
  ({ request, url }) =>
    request.method === "GET" &&
    url.origin === self.location.origin &&
    (url.pathname.startsWith("/app/assets/") || url.pathname.startsWith("/app/wb/")),
  new CacheFirst({
    cacheName: STATIC_CACHE,
    plugins: [
      new ExpirationPlugin({
        maxEntries: 400,
        maxAgeSeconds: STATIC_MAX_AGE_SECONDS,
        purgeOnQuotaError: true,
      }),
    ],
  }),
);

async function fetchWithTimeout(request) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS);
  try {
    return await fetch(request, { signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

async function navigationFallback(request) {
  try {
    return await fetchWithTimeout(request);
  } catch {
    const offline = await matchPrecache(OFFLINE_URL);
    return (
      offline ||
      new Response("Offline", {
        status: 503,
        headers: { "content-type": "text/plain; charset=utf-8" },
      })
    );
  }
}

registerRoute(({ request }) => request.mode === "navigate", navigationFallback);

self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "SKIP_WAITING") {
    self.skipWaiting();
  }
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});
