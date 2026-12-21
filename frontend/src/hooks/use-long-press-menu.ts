"use client";

import { type MouseEvent, type PointerEvent, useEffect, useState } from "react";

import { createLongPress, type PressPoint } from "@/lib/long-press";

// В поле ввода долгое нажатие — это выделение и вставка текста системой, а не меню строки.
const EDITABLE = "input, textarea, select, [contenteditable=''], [contenteditable='true']";

/** Меню можно открыть: элемент на странице, не заморожен (его тащат) и человек не выделяет в нём текст. */
function canOpenOn(element: Element): boolean {
  if (!element.isConnected || element.closest("[inert]") !== null) return false;
  const selection = window.getSelection();
  return selection === null || selection.isCollapsed || !selection.containsNode(element, true);
}

/** Открывает контекстное меню элемента под пальцем тем же событием, что и правая кнопка мыши. */
function openContextMenu(element: Element, point: PressPoint): boolean {
  if (!canOpenOn(element)) return false;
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

function createMenuPress() {
  let element: Element | null = null;
  let stopScroll: (() => void) | null = null;
  const release = () => {
    stopScroll?.();
    stopScroll = null;
  };
  const press = createLongPress({
    onLongPress: (point) => {
      release();
      return element !== null && openContextMenu(element, point);
    },
  });
  const cancel = () => {
    press.cancel();
    release();
  };
  const watchScroll = () => {
    if (stopScroll !== null) return;
    // Прокрутка вложенного списка не всплывает, но видна окну на стадии перехвата.
    window.addEventListener("scroll", cancel, { capture: true, passive: true });
    stopScroll = () => window.removeEventListener("scroll", cancel, { capture: true });
  };

  return {
    cancel,
    handlers: {
      onPointerDown(event: PointerEvent<Element>) {
        if (event.pointerType === "mouse") return;
        if (event.target instanceof Element && event.target.closest(EDITABLE) !== null) return;
        element = event.currentTarget;
        press.down(event);
        watchScroll();
      },
      onPointerMove: (event: PointerEvent<Element>) => press.move(event),
      onPointerUp(event: PointerEvent<Element>) {
        press.up(event);
        release();
      },
      onPointerCancel: cancel,
      // Меню уже открывается: системным долгим нажатием (Android) или событием отсюда.
      onContextMenu: cancel,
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
 * кнопка мыши, в точке касания. Прокрутка, второй палец, сдвиг и короткое нажатие меню не открывают; палец,
 * отпущенный после срабатывания, не нажимает строку под собой. На мышь обработчики не влияют.
 */
export function useLongPressMenu() {
  const [press] = useState(createMenuPress);
  useEffect(() => press.cancel, [press]);
  return press.handlers;
}
