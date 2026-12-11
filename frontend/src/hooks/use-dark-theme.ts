import { useSyncExternalStore } from "react";

// Тема сайта — класс `dark` на <html>: его ставят настройки пользователя, а не системная тема браузера.
function subscribe(onChange: () => void) {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
  return () => observer.disconnect();
}

const getSnapshot = () => document.documentElement.classList.contains("dark");
const getServerSnapshot = () => false;

/** Включена ли тёмная тема сайта; меняется вместе с переключателем темы. */
export function useDarkTheme(): boolean {
  return useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
}
