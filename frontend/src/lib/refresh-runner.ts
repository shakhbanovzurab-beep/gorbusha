/*
 * Запуск перечитывания экрана без лишних запросов: одно чтение за раз, поводы за короткую паузу (фокус окна и
 * показ вкладки приходят парой) сливаются в одно. Повод, пришедший во время чтения, не теряется: начатое чтение
 * могло уйти раньше изменения, поэтому после него идёт ещё одно.
 */

/** Пауза, внутри которой повторный повод не начинает новое чтение. */
export const REFRESH_GAP_MS = 300;

export interface RefreshRunner {
  /** Повод перечитать: запускает чтение, если оно сейчас уместно. */
  run(): void;
  /** Плановая сверка: только если сейчас ничего не читается. */
  tick(): void;
  /** Больше не запускать: экран ушёл. */
  stop(): void;
}

export function createRefreshRunner(
  refresh: () => unknown,
  now: () => number = Date.now,
  gapMs = REFRESH_GAP_MS,
): RefreshRunner {
  let running = false;
  let again = false;
  let stopped = false;
  let startedAt = Number.NEGATIVE_INFINITY;

  const start = () => {
    running = true;
    again = false;
    startedAt = now();
    void Promise.resolve()
      .then(refresh)
      .catch(() => {
        // Экран сам сообщает о сбое своего чтения; тихое перечитывание не должно ломать следующие.
      })
      .finally(() => {
        running = false;
        if (again && !stopped) start();
      });
  };

  return {
    run() {
      if (stopped || now() - startedAt < gapMs) return;
      if (running) again = true;
      else start();
    },
    tick() {
      if (!stopped && !running) start();
    },
    stop() {
      stopped = true;
    },
  };
}
