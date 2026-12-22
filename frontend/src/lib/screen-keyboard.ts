// Меньше — это панель браузера, а не клавиатура.
const KEYBOARD_FROM = 120;

const FIELD = 'input:not([type="checkbox"], [type="radio"], [type="range"], [type="color"], [type="file"]), textarea';

export interface ViewportSize {
  /** Высота окна сейчас и наибольшая при этой же ширине: Android сжимает окно под клавиатуру, iOS — нет. */
  windowHeight: number;
  tallest: number;
  /** Видимая часть окна и её сдвиг: iOS кладёт клавиатуру поверх страницы. */
  visibleHeight: number;
  visibleTop: number;
}

/** Открыта ли клавиатура и сколько нижней части окна она закрывает. */
export function keyboardOf(size: ViewportSize): { open: boolean; inset: number } {
  const open = size.tallest - size.visibleHeight > KEYBOARD_FROM;
  return { open, inset: open ? Math.max(0, Math.round(size.windowHeight - size.visibleHeight - size.visibleTop)) : 0 };
}

const editing = () => {
  const active = document.activeElement;
  return active instanceof HTMLElement && (active.isContentEditable || active.matches(FIELD));
};

let started = false;

/**
 * Сообщает CSS об экранной клавиатуре: `data-keyboard` и `--keyboard-inset` на <html>. Дальше всё делают стили
 * (styles/app-shell.css, styles/responsive.css): диалоги и шторки поднимаются, нижняя панель уходит.
 */
export function watchScreenKeyboard(): void {
  const view = window.visualViewport;
  if (started || !view) return;
  started = true;
  const root = document.documentElement;
  let width = 0;
  let tallest = 0;

  const update = () => {
    if (window.innerWidth !== width) {
      width = window.innerWidth;
      tallest = 0;
    }
    tallest = Math.max(tallest, window.innerHeight);
    // При увеличении жестом видимая часть меньше окна и без клавиатуры.
    const readable = view.scale === 1 && editing();
    const { open, inset } = readable
      ? keyboardOf({
          windowHeight: window.innerHeight,
          tallest,
          visibleHeight: view.height,
          visibleTop: view.offsetTop,
        })
      : { open: false, inset: 0 };
    root.toggleAttribute("data-keyboard", open);
    const value = `${inset}px`;
    if (root.style.getPropertyValue("--keyboard-inset") !== value) root.style.setProperty("--keyboard-inset", value);
  };

  update();
  view.addEventListener("resize", update);
  view.addEventListener("scroll", update);
  document.addEventListener("focusin", update);
  document.addEventListener("focusout", update);
}
