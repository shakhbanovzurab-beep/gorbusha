import { type PointerEvent, useRef } from "react";

const TRIGGER = 56;
const LIMIT = 72;
const SLOP = 10;

/**
 * Смахнуть сообщение влево — ответить. Вертикальное движение остаётся прокруткой; то же действие есть в меню
 * сообщения, поэтому жест — ускорение, а не единственный путь.
 */
export function useSwipeReply(onReply: (() => void) | null) {
  const start = useRef<{ x: number; y: number; sliding: boolean } | null>(null);

  const settle = (element: HTMLElement) => {
    element.style.transform = "";
    start.current = null;
  };
  const shiftOf = (event: PointerEvent) => Math.max(-LIMIT, Math.min(0, event.clientX - (start.current?.x ?? 0)));

  if (onReply === null) return {};
  return {
    onPointerDown: (event: PointerEvent<HTMLElement>) => {
      // Ползунок голосового тянут в ту же сторону: это перемотка, а не ответ.
      const slider = event.target instanceof Element && event.target.closest("input") !== null;
      if (event.pointerType !== "mouse" && event.isPrimary && !slider)
        start.current = { x: event.clientX, y: event.clientY, sliding: false };
    },
    onPointerMove: (event: PointerEvent<HTMLElement>) => {
      const from = start.current;
      if (!from) return;
      const across = from.x - event.clientX;
      const along = Math.abs(event.clientY - from.y);
      if (!from.sliding && along > SLOP && along > across) start.current = null;
      else if (from.sliding || across > SLOP) {
        from.sliding = true;
        event.currentTarget.style.transform = `translateX(${shiftOf(event)}px)`;
      }
    },
    onPointerUp: (event: PointerEvent<HTMLElement>) => {
      const reached = start.current?.sliding && shiftOf(event) <= -TRIGGER;
      settle(event.currentTarget);
      if (reached) onReply();
    },
    onPointerCancel: (event: PointerEvent<HTMLElement>) => settle(event.currentTarget),
  };
}
