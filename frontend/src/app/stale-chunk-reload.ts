const RELOAD_KEY = "cabinet:stale-chunk-reload";
const RELOAD_INTERVAL_MS = 10_000;

// Сообщения браузеров о недогруженном модуле: Chrome, Firefox и Safari пишут их по-разному.
const STALE_CHUNK = /dynamically imported module|Importing a module script failed|error loading dynamically imported/i;

/** Можно ли перезагрузиться ради новой сборки: не чаще раза в 10 с, чтобы настоящий сбой не зациклился. */
export function mayReloadForNewBuild(): boolean {
  try {
    return Date.now() - Number(sessionStorage.getItem(RELOAD_KEY) ?? 0) >= RELOAD_INTERVAL_MS;
  } catch {
    // Хранилище недоступно (приватный режим): перезагрузка всё равно лучше упавшей страницы.
    return true;
  }
}

/** Перезагрузить страницу ради новой сборки, если можно; возвращает, пошла ли перезагрузка. */
export function reloadForNewBuild(): boolean {
  if (!mayReloadForNewBuild()) return false;
  try {
    sessionStorage.setItem(RELOAD_KEY, String(Date.now()));
  } catch {
    // Без хранилища защита от зацикливания слабее, но страница всё равно получает новую сборку.
  }
  window.location.reload();
  return true;
}

/** Ошибка — это файл прошлой сборки, которого после релиза уже нет на сервере. */
export function isStaleChunkError(error: unknown): boolean {
  return error instanceof Error && STALE_CHUNK.test(error.message);
}

/**
 * После релиза файлов прошлой сборки нет, и страница, грузящая чанк старой сборки, падает. Перезагрузка
 * получает новую сборку.
 */
export function reloadOnStaleChunk(): void {
  window.addEventListener("vite:preloadError", (event) => {
    if (reloadForNewBuild()) event.preventDefault();
  });
}
