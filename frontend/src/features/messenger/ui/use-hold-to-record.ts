import { useEffect, useRef, useState } from "react";

import type { RecordingMode } from "../model/recorder";
import { DOUBLE_PRESS_MS, DoublePress } from "./double-press";
import type { Recorder } from "./use-recorder";

const HOLD_MS = 220;
const CLICK_AFTER_TOUCH_MS = 700;
const CANCEL_AT = 96;
const LOCK_AT = 72;

/** Куда увели палец от кнопки: влево — отмена, вверх — закрепить запись и убрать руку. */
export type HoldMove = "hold" | "cancel" | "lock";

export function holdMove(across: number, up: number): HoldMove {
  if (across >= CANCEL_AT && across > up) return "cancel";
  return up >= LOCK_AT ? "lock" : "hold";
}

/**
 * Кнопка записи. Пальцем, как в Telegram: держат — запись идёт, отпустили — ушла; короткое касание, одно или
 * двойное, меняет голос на видео. Мышью и с клавиатуры: одно нажатие начинает закреплённую запись с кнопками,
 * двойное меняет голос на видео и ничего не записывает.
 */
export function useHoldToRecord(recorder: Recorder, mode: RecordingMode, switchMode: () => void) {
  const [shift, setShift] = useState(0);
  const release = useRef<(() => void) | null>(null);
  const touchedAt = useRef(Number.NEGATIVE_INFINITY);
  const tappedAt = useRef(Number.NEGATIVE_INFINITY);
  const [clicks] = useState(() => new DoublePress());
  useEffect(
    () => () => {
      release.current?.();
      clicks.forget();
    },
    [clicks],
  );

  // Второе касание двойного нажатия не возвращает прежний режим.
  const tap = () => {
    const at = performance.now();
    if (at - tappedAt.current > DOUBLE_PRESS_MS) switchMode();
    tappedAt.current = at;
  };

  const press = (event: React.PointerEvent<HTMLElement>) => {
    if (event.pointerType === "mouse" || !event.isPrimary) return;
    const from = { x: event.clientX, y: event.clientY };
    let held = false;
    const timer = window.setTimeout(() => {
      held = true;
      navigator.vibrate?.(20);
      void recorder.start(mode, false);
    }, HOLD_MS);
    const stop = () => {
      window.clearTimeout(timer);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", lost);
      release.current = null;
      touchedAt.current = performance.now();
      setShift(0);
    };
    const move = (at: PointerEvent) => {
      const across = Math.max(0, from.x - at.clientX);
      const going = holdMove(across, from.y - at.clientY);
      setShift(Math.min(across, CANCEL_AT));
      if (!held || going === "hold") return;
      stop();
      if (going === "cancel") recorder.cancel();
      else recorder.lock();
    };
    const up = () => {
      stop();
      if (held) recorder.release();
      else tap();
    };
    // Систему отвлекли (запрос доступа, шторка): запись не теряется, а закрепляется.
    const lost = () => {
      stop();
      if (held) recorder.lock();
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", lost);
    release.current = stop;
  };

  return {
    /** Насколько палец ушёл к отмене, 0..1. */
    toCancel: shift / CANCEL_AT,
    handlers: {
      onPointerDown: press,
      onClick: () => {
        // Следом за касанием браузер шлёт click; оно уже обработано выше.
        if (performance.now() - touchedAt.current <= CLICK_AFTER_TOUCH_MS) return;
        clicks.press(() => void recorder.start(mode, true), switchMode);
      },
      onContextMenu: (event: React.MouseEvent) => event.preventDefault(),
    },
  };
}
