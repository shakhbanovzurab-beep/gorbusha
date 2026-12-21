import type { QueryClient } from "@tanstack/react-query";

/**
 * Запустить ленту изменений данных, загрузив её отдельно от начального бандла: первому показу страницы она не
 * нужна. Возвращает остановку; остановка до загрузки отменяет запуск.
 */
export function startLiveSyncLater(client: QueryClient): () => void {
  let stop: (() => void) | null = null;
  let stopped = false;
  void import("./live-sync")
    .then(({ startLiveSync }) => {
      if (!stopped) stop = startLiveSync(client);
    })
    .catch(() => {
      // Модуль не загрузился: экраны всё равно перечитывают данные при возвращении на вкладку и по таймерам.
    });
  return () => {
    stopped = true;
    stop?.();
  };
}
