"use client";

import { type MouseEvent, type PointerEvent, useEffect, useState } from "react";

import { createLongPress, type PressPoint } from "@/lib/long-press";

// В поле ввода долгое нажатие — это выделение и вставка текста системой, а не меню строки.
const EDITABLE = "input, textarea, select, [contenteditable=''], [contenteditable='true']";
// Атрибут на <html>, пока палец держит триггер: styles/responsive.css запрещает выделение и системную выноску.
const HOLDING = "longPress";

/** Открывает контекстное меню элемента под пальцем тем же событием, что и правая кнопка мыши. */
function openContextMenu(element: Element, point: PressPoint): boolean {
  // Замороженный элемент (карточку тащат) меню не открывает.
  if (!element.isConnected || element.closest("[inert]") !== null) return false;
  // Выделение, которое браузер успел начать долгим нажатием, снимается: человек звал меню, а не выделял текст.
  window.getSelection()?.removeAllRanges();
  const event = new window.MouseEvent("contextmenu", {
    bubbles: true,
    cancelable: true,
    clientX: point.x,
    clientY: point.y,
    view: window,
  });
  element.dispatchEvent(event);
  return true;
}

/** Пока палец лежит: текст не выделяется, а прокрутка отменяет нажатие. Возвращает снятие обоих запретов. */
function holdPage(onScroll: () => void) {
  const root = document.documentElement;
  const preventSelection = (event: Event) => event.preventDefault();
  root.dataset[HOLDING] = "";
  document.addEventListener("selectstart", preventSelection, { capture: true });
  // Прокрутка вложенного списка не всплывает, но видна окну на стадии перехвата.
  window.addEventListener("scroll", onScroll, { capture: true, passive: true });
  return {
    stopScrollWatch: () => window.removeEventListener("scroll", onScroll, { capture: true }),
    release() {
      window.removeEventListener("scroll", onScroll, { capture: true });
      document.removeEventListener("selectstart", preventSelection, { capture: true });
      delete root.dataset[HOLDING];
    },
  };
}

function createMenuPress() {
  let element: Element | null = null;
  let hold: ReturnType<typeof holdPage> | null = null;
  const release = () => {
    hold?.release();
    hold = null;
    document.removeEventListener("pointerup", release, { capture: true });
    document.removeEventListener("pointercancel", release, { capture: true });
  };
  const press = createLongPress({
    onLongPress: (point) => {
      // Меню открыто: прокрутка его уже не отменяет, а выделение запрещено, пока палец не отпущен.
      hold?.stopScrollWatch();
      return element !== null && openContextMenu(element, point);
    },
  });
  const cancel = () => {
    press.cancel();
    release();
  };

  return {
    cancel,
    handlers: {
      onPointerDown(event: PointerEvent<Element>) {
        if (event.pointerType === "mouse") return;
        if (event.target instanceof Element && event.target.closest(EDITABLE) !== null) return;
        element = event.currentTarget;
        press.down(event);
        if (hold !== null) return;
        hold = holdPage(cancel);
        // Палец могут отпустить и не над триггером: запреты снимаются по любому отпусканию на странице.
        document.addEventListener("pointerup", release, { capture: true });
        document.addEventListener("pointercancel", release, { capture: true });
      },
      onPointerMove: (event: PointerEvent<Element>) => press.move(event),
      onPointerUp: (event: PointerEvent<Element>) => press.up(event),
      onPointerCancel: cancel,
      // Меню уже открывается: системным долгим нажатием (Android) или событием отсюда.
      onContextMenu: () => press.cancel(),
      onClickCapture(event: MouseEvent<Element>) {
        if (!press.swallowsClick()) return;
        event.preventDefault();
        event.stopPropagation();
      },
    },
  };
}

/**
 * Обработчики для триггера контекстного меню: долгое нажатие пальцем (500 мс) открывает то же меню, что правая
 * кнопка мыши, в точке касания. Пока палец лежит, текст страницы не выделяется и системная выноска не появляется.
 * Прокрутка, второй палец, сдвиг и короткое нажатие меню не открывают; палец, отпущенный после срабатывания, не
 * нажимает строку под собой. На мышь обработчики не влияют.
 */
export function useLongPressMenu() {
  const [press] = useState(createMenuPress);
  useEffect(() => press.cancel, [press]);
  return press.handlers;
}
