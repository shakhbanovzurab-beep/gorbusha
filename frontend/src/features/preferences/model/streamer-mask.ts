import { hasSensitiveText, sensitiveSpans } from "../domain/sensitive-text";

/** Имя подсветки в CSS: `::highlight(streamer-sensitive)` размывает отмеченные отрезки. */
export const SENSITIVE_HIGHLIGHT = "streamer-sensitive";

// Текст этих элементов не показывается как текст страницы или его размывает CSS целиком.
const SKIPPED = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "TEMPLATE", "TEXTAREA"]);
// Место, которое человек явно открыл для чтения (размеры шрифта в настройках внешнего вида).
const OPEN_ZONE = '[data-sensitive="false"]';

function skipped(node: Text): boolean {
  const parent = node.parentElement;
  return parent === null || SKIPPED.has(parent.tagName) || parent.closest(OPEN_ZONE) !== null;
}

/**
 * Размывает числа в тексте всей страницы, не трогая DOM: отрезки с цифрами отмечаются диапазонами Custom
 * Highlight API, а CSS рисует их размытыми. React-узлы не меняются, раскладка не сдвигается, порталы
 * (подсказки, меню, диалоги) попадают под тот же наблюдатель — они тоже в document.body.
 *
 * Обход страницы — один раз при включении; дальше наблюдатель берёт только изменённые узлы. Его колбэк —
 * микрозадача до отрисовки, поэтому новое число ни одного кадра не видно открытым. Выключенный режим
 * наблюдателя не держит. Без Highlight API размывается всё содержимое
 * панели (`data-streamer-fallback`): лучше скрыть лишнее, чем показать число.
 */
export function createStreamerMask(root: () => HTMLElement = () => document.body) {
  const ranges = new Map<Text, Range[]>();
  let highlight: Highlight | null = null;
  let observer: MutationObserver | null = null;

  function forget(node: Text) {
    const old = ranges.get(node);
    if (!old || !highlight) return;
    for (const range of old) highlight.delete(range);
    ranges.delete(node);
  }

  function mark(node: Text) {
    forget(node);
    if (!highlight || !node.isConnected || skipped(node) || !hasSensitiveText(node.data)) return;
    const marked = sensitiveSpans(node.data).map(([start, end]) => {
      const range = new Range();
      range.setStart(node, start);
      range.setEnd(node, end);
      highlight?.add(range);
      return range;
    });
    ranges.set(node, marked);
  }

  function walk(node: Node, visit: (text: Text) => void) {
    if (node.nodeType === Node.TEXT_NODE) return visit(node as Text);
    const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    for (let text = walker.nextNode(); text !== null; text = walker.nextNode()) visit(text as Text);
  }

  function onMutations(records: MutationRecord[]) {
    const changed = new Set<Node>();
    for (const record of records) {
      // Ушедшие узлы больше не размываются: их диапазоны выбрасываются.
      for (const removed of record.removedNodes) walk(removed, forget);
      if (record.type === "characterData") changed.add(record.target);
      for (const added of record.addedNodes) changed.add(added);
    }
    for (const node of changed) walk(node, mark);
  }

  return {
    start() {
      if (observer) return;
      if (typeof CSS === "undefined" || !("highlights" in CSS)) {
        document.documentElement.setAttribute("data-streamer-fallback", "");
        return;
      }
      highlight = new Highlight();
      CSS.highlights.set(SENSITIVE_HIGHLIGHT, highlight);
      observer = new MutationObserver(onMutations);
      observer.observe(root(), { subtree: true, childList: true, characterData: true });
      walk(root(), mark);
    },

    stop() {
      observer?.disconnect();
      observer = null;
      ranges.clear();
      highlight = null;
      if (typeof CSS !== "undefined" && "highlights" in CSS) CSS.highlights.delete(SENSITIVE_HIGHLIGHT);
      document.documentElement.removeAttribute("data-streamer-fallback");
    },
  };
}
