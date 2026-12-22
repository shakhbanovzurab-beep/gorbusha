import { type RefObject, useEffect } from "react";

// Меньше — это панель браузера, а не клавиатура.
const KEYBOARD_FROM = 120;

function fit(element: HTMLElement, view: VisualViewport): void {
  const open = view.scale === 1 && window.innerHeight - view.height > KEYBOARD_FROM;
  if (!open) {
    element.style.height = "";
    return;
  }
  // iOS сдвигает страницу к полю; экран уже помещается целиком, поэтому сдвиг возвращается.
  window.scrollTo(0, 0);
  element.style.height = `${view.height - (element.getBoundingClientRect().top + window.scrollY)}px`;
}

/**
 * Экранная клавиатура не меняет `dvh`: она ложится поверх страницы и закрывает поле ввода. Пока она открыта,
 * высота мессенджера равна видимой части экрана под шапкой кабинета.
 */
export function useKeyboardInset(root: RefObject<HTMLElement | null>): void {
  useEffect(() => {
    const view = window.visualViewport;
    if (!view) return;
    const resize = () => {
      if (root.current) fit(root.current, view);
    };
    resize();
    view.addEventListener("resize", resize);
    return () => view.removeEventListener("resize", resize);
  }, [root]);
}
