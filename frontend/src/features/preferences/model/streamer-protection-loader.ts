type Protection = { start: () => void; stop: () => void };

/*
 * Модуль размытия нужен, только пока числа скрыты, поэтому он не входит в начальный JS: грузится, когда режим
 * стримера включён или ещё не известен. Охрана панели ждёт `protectionReady()` вместе с настройками, так что
 * страница с данными не рисуется раньше, чем размытие работает.
 */
let loading: Promise<Protection> | null = null;
let ready: Promise<void> = Promise.resolve();
let wanted = false;

const load = () => {
  loading ??= import("./streamer-protection").then((module) => module.createStreamerProtection());
  return loading;
};

/** Загрузить модуль заранее — раздел настроек делает это, чтобы включение режима действовало в тот же кадр. */
export function preloadProtection(): void {
  void load().catch(() => undefined);
}

/** Включить или выключить размытие; повторный вызов с тем же значением ничего не делает. */
export function setProtection(on: boolean): void {
  if (on === wanted) return;
  wanted = on;
  if (on) {
    ready = load().then((protection) => {
      if (wanted) protection.start();
    });
  } else if (loading !== null) {
    void loading.then((protection) => {
      if (!wanted) protection.stop();
    });
  }
}

/** Готово ли размытие, если оно нужно; загрузка модуля не удалась — ожидание не виснет. */
export function protectionReady(): Promise<void> {
  return ready.catch(() => undefined);
}
