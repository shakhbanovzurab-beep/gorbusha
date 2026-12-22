import { type KeyboardEvent, type PointerEvent, useRef, useState } from "react";

import { type Box, movedPlace, type WindowPlace } from "../domain/window-place";

const KEY_STEP = 24;
const ARROWS: Record<string, readonly [number, number] | undefined> = {
  ArrowLeft: [-KEY_STEP, 0],
  ArrowRight: [KEY_STEP, 0],
  ArrowUp: [0, -KEY_STEP],
  ArrowDown: [0, KEY_STEP],
};

/** Выбранное место живёт, пока открыта страница: окошко не прыгает после сворачивания и в новом звонке. */
let remembered: WindowPlace | null = null;

/** Сдвиг на −100 % собственного размера у дальнего края не даёт окошку выйти за область. */
const styleOf = ({ x, y }: WindowPlace) => ({
  inset: `${y * 100}% auto auto ${x * 100}%`,
  transform: `translate(${-x * 100}%, ${-y * 100}%)`,
});

const prevent = (event: Event) => event.preventDefault();

/**
 * Касание окошка — только перетаскивание. Без этого после рывка браузер ещё около секунды «катит» жест и съедает
 * следующее касание, то есть кнопку звонка. React слушает `touchstart` пассивно, поэтому слушатель свой.
 */
function ownTouches(element: HTMLElement | null) {
  element?.addEventListener("touchstart", prevent, { passive: false });
  return () => element?.removeEventListener("touchstart", prevent);
}

interface Drag {
  pointerId: number;
  x: number;
  y: number;
  area: Box;
  item: Box;
}

/**
 * Окошко, которое тащат мышью, пальцем или двигают стрелками внутри родителя. Место пишется прямо в стиль:
 * перетаскивание не перерисовывает звонок.
 */
export function useDragPlace() {
  const [initial] = useState(() => (remembered ? styleOf(remembered) : undefined));
  const drag = useRef<Drag | null>(null);

  const put = (element: HTMLElement, area: Box, item: Box, dx: number, dy: number) => {
    remembered = movedPlace(area, item, dx, dy);
    Object.assign(element.style, styleOf(remembered));
  };
  const boxes = (element: HTMLElement) => {
    const area = element.parentElement;
    return area ? { area: area.getBoundingClientRect(), item: element.getBoundingClientRect() } : null;
  };
  const drop = (event: PointerEvent<HTMLElement>) => {
    if (drag.current?.pointerId === event.pointerId) drag.current = null;
  };

  return {
    ref: ownTouches,
    style: initial,
    onPointerDown: (event: PointerEvent<HTMLElement>) => {
      const found = boxes(event.currentTarget);
      if (drag.current || !found || event.button !== 0) return;
      event.currentTarget.setPointerCapture(event.pointerId);
      drag.current = { pointerId: event.pointerId, x: event.clientX, y: event.clientY, ...found };
    },
    onPointerMove: (event: PointerEvent<HTMLElement>) => {
      const from = drag.current;
      if (from?.pointerId !== event.pointerId) return;
      put(event.currentTarget, from.area, from.item, event.clientX - from.x, event.clientY - from.y);
    },
    onPointerUp: drop,
    onPointerCancel: drop,
    onKeyDown: (event: KeyboardEvent<HTMLElement>) => {
      const step = ARROWS[event.key];
      const found = boxes(event.currentTarget);
      if (!step || !found) return;
      event.preventDefault();
      put(event.currentTarget, found.area, found.item, ...step);
    },
  };
}
