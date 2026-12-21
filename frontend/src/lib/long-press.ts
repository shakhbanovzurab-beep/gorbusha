/*
 * Долгое нажатие пальцем или пером: то, чем на телефоне и планшете зовут контекстное меню вместо правой кнопки.
 * Срабатывает, если палец пролежал на месте полсекунды. Сдвиг дальше допуска (прокрутка, выделение), второй палец,
 * отпускание раньше срока или отмена жеста браузером нажатие отменяют. Мышь сюда не попадает: у неё правая кнопка.
 */

/** Сколько держать палец, чтобы открыть меню. */
export const LONG_PRESS_MS = 500;
/** На сколько пикселей палец может сместиться, оставаясь «на месте». */
export const LONG_PRESS_TOLERANCE_PX = 10;
/** Щелчок в это время после срабатывания — отпущенный палец, а не новое нажатие. */
export const RELEASE_CLICK_MS = 1_000;

/** Что контроллер читает из события указателя. */
export interface PressInput {
  readonly pointerId: number;
  readonly pointerType: string;
  readonly isPrimary: boolean;
  readonly clientX: number;
  readonly clientY: number;
}

export interface PressPoint {
  readonly x: number;
  readonly y: number;
}

export interface LongPressTimers {
  set(callback: () => void, delayMs: number): number;
  clear(handle: number): void;
}

export interface LongPressOptions {
  /** Нажатие состоялось; вернуть false, если открывать сейчас нельзя (тогда отпускание — обычный щелчок). */
  readonly onLongPress: (point: PressPoint) => boolean;
  readonly delayMs?: number;
  readonly tolerancePx?: number;
  readonly timers?: LongPressTimers;
  readonly now?: () => number;
}

const browserTimers: LongPressTimers = {
  set: (callback, delayMs) => window.setTimeout(callback, delayMs),
  clear: (handle) => window.clearTimeout(handle),
};

export function createLongPress({
  onLongPress,
  delayMs = LONG_PRESS_MS,
  tolerancePx = LONG_PRESS_TOLERANCE_PX,
  timers = browserTimers,
  now = Date.now,
}: LongPressOptions) {
  let press: { id: number; x: number; y: number; timer: number } | null = null;
  let firedAt = Number.NEGATIVE_INFINITY;

  const cancel = () => {
    if (press !== null) timers.clear(press.timer);
    press = null;
  };

  return {
    /** Палец коснулся. Второй палец — уже жест (масштаб, прокрутка), а не нажатие. */
    down(input: PressInput) {
      if (input.pointerType === "mouse") return;
      if (press !== null || !input.isPrimary) {
        cancel();
        return;
      }
      const point = { x: input.clientX, y: input.clientY };
      const timer = timers.set(() => {
        press = null;
        if (onLongPress(point)) firedAt = now();
      }, delayMs);
      press = { id: input.pointerId, ...point, timer };
    },
    /** Палец сдвинулся: дальше допуска — это прокрутка или выделение. */
    move(input: PressInput) {
      if (press === null || input.pointerId !== press.id) return;
      if (Math.hypot(input.clientX - press.x, input.clientY - press.y) > tolerancePx) cancel();
    },
    /** Палец отпущен раньше срока: обычное нажатие. */
    up(input: PressInput) {
      if (press !== null && input.pointerId === press.id) cancel();
    },
    /** Браузер забрал жест себе, страница прокрутилась или меню открылось иначе. */
    cancel,
    /** Этот щелчок — отпущенный после срабатывания палец: его не должен получить элемент под пальцем. */
    swallowsClick(): boolean {
      const swallow = now() - firedAt < RELEASE_CLICK_MS;
      firedAt = Number.NEGATIVE_INFINITY;
      return swallow;
    },
  };
}

export type LongPress = ReturnType<typeof createLongPress>;
