import { setCopyTransform } from "@/lib/copy-text";

import { hasSensitiveText, maskDigits } from "../domain/sensitive-text";

/**
 * Обходные пути, которыми число может показаться на экране мимо размытия, пока режим стримера активен:
 *
 * - подсказка браузера из атрибута `title`: её не стилизовать, поэтому на время наведения атрибут с цифрами
 *   снимается и возвращается, когда указатель уходит; React его не перезаписывает, пока не изменится сам проп;
 * - копирование выделенного текста и кнопки «Скопировать»: в буфер попадают точки вместо цифр, чтобы
 *   вставка в чат трансляции или в заметку на экране не раскрыла значение.
 */
export function createStreamerGuards() {
  const hiddenTitles = new WeakMap<Element, string>();
  let active = false;

  function onPointerOver(event: PointerEvent) {
    const target = event.target instanceof Element ? event.target.closest("[title]") : null;
    const title = target?.getAttribute("title");
    if (!target || !title || !hasSensitiveText(title)) return;
    hiddenTitles.set(target, title);
    target.removeAttribute("title");
    // Подпись остаётся доступной, но без цифр: её читают вспомогательные технологии.
    if (!target.hasAttribute("aria-label")) target.setAttribute("aria-description", maskDigits(title));
  }

  function restore(target: Element) {
    const title = hiddenTitles.get(target);
    if (title === undefined) return;
    hiddenTitles.delete(target);
    if (!target.hasAttribute("title")) target.setAttribute("title", title);
    target.removeAttribute("aria-description");
  }

  function onPointerOut(event: PointerEvent) {
    const target = event.target instanceof Element ? event.target.closest("[aria-description]") : null;
    if (target && !target.contains(event.relatedTarget as Node | null)) restore(target);
  }

  function onCopy(event: ClipboardEvent) {
    const text = document.getSelection()?.toString() ?? "";
    if (!event.clipboardData || !hasSensitiveText(text)) return;
    event.clipboardData.setData("text/plain", maskDigits(text));
    event.preventDefault();
  }

  return {
    start() {
      if (active) return;
      active = true;
      document.addEventListener("pointerover", onPointerOver, { capture: true, passive: true });
      document.addEventListener("pointerout", onPointerOut, { capture: true, passive: true });
      document.addEventListener("copy", onCopy, { capture: true });
      setCopyTransform(maskDigits);
    },
    stop() {
      if (!active) return;
      active = false;
      document.removeEventListener("pointerover", onPointerOver, { capture: true });
      document.removeEventListener("pointerout", onPointerOut, { capture: true });
      document.removeEventListener("copy", onCopy, { capture: true });
      setCopyTransform(null);
      for (const target of document.querySelectorAll("[aria-description]")) restore(target);
    },
  };
}
