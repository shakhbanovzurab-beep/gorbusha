// Загрузка страницы через service worker: сеть с пределом ожидания, без сети — офлайн-страница.
const FETCH_TIMEOUT_MS = 4500;

/**
 * Перенаправление остаётся браузеру (`redirect: "manual"`): иначе страница по ссылке `/meet/…` приходит уже
 * готовой, адрес в строке не меняется, и кабинет показывает 404.
 */
async function fetchPage(request) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS);
  try {
    return await fetch(request, { signal: controller.signal, redirect: "manual" });
  } finally {
    clearTimeout(timer);
  }
}

export async function openPage(request, offlinePage) {
  try {
    return await fetchPage(request);
  } catch {
    const offline = await offlinePage();
    return (
      offline ||
      new Response("Offline", {
        status: 503,
        headers: { "content-type": "text/plain; charset=utf-8" },
      })
    );
  }
}
