/* global document, getComputedStyle, innerWidth */
/**
 * Выполняется в странице: что на текущей ширине уходит за край, что мельче пальца и какие поля заставят iOS
 * увеличить страницу. Прокручиваемые вбок ленты и таблицы не считаются: их содержимое достижимо.
 */
export function probe() {
  const TOLERANCE = 1;
  const MIN_TARGET = 32;
  const TARGETS =
    "button, a[href], input:not([type=hidden]), select, textarea, [role=tab], [role=switch], [role=checkbox]";
  const name = (element) => {
    const label = element.getAttribute("aria-label") ?? element.textContent?.trim() ?? "";
    const slot = element.dataset?.slot ? `[${element.dataset.slot}]` : "";
    return `${element.tagName.toLowerCase()}${slot} “${label.replaceAll(/\s+/g, " ").slice(0, 40)}”`;
  };
  const visible = (element) => {
    const box = element.getBoundingClientRect();
    return (
      box.width > 1 && box.height > 1 && element.checkVisibility({ opacityProperty: true, visibilityProperty: true })
    );
  };
  const ancestors = function* (element) {
    for (let node = element.parentElement; node && node !== document.body; node = node.parentElement) yield node;
  };
  const scrollsSideways = (node) => /auto|scroll/.test(getComputedStyle(node).overflowX);
  const reachable = (element) => [...ancestors(element)].some(scrollsSideways);
  // Длинное имя, которое родитель закончил многоточием, оформлено намеренно.
  const ellipsized = (element) =>
    [...ancestors(element)].some((node) => getComputedStyle(node).textOverflow === "ellipsis");
  const inert = (element) => element.closest("[inert], [aria-hidden=true], .sr-only, .leaflet-container, canvas, svg");

  const clipped = [];
  for (const element of document.querySelectorAll("#root *, [data-radix-portal] *, [role=dialog] *")) {
    const box = element.getBoundingClientRect();
    if (box.right <= innerWidth + TOLERANCE && box.left >= -TOLERANCE) continue;
    if (inert(element) || !visible(element) || reachable(element) || ellipsized(element)) continue;
    // Заливка шкалы сдвигается внутри своей обрезанной дорожки: ни текста, ни управления в ней нет.
    if (!element.textContent?.trim() && !element.matches(TARGETS) && !element.querySelector(TARGETS)) continue;
    if (element.parentElement && clipped.some((item) => item.element.contains(element))) continue;
    clipped.push({ element, by: Math.round(Math.max(box.right - innerWidth, -box.left)) });
  }

  const small = [];
  for (const element of document.querySelectorAll(TARGETS)) {
    if (inert(element) || !visible(element)) continue;
    // Ссылка внутри строки текста не обязана быть размером с палец (WCAG 2.5.8, исключение «inline»).
    if (element.tagName === "A" && getComputedStyle(element).display === "inline") continue;
    const box = element.getBoundingClientRect();
    const after = getComputedStyle(element, "::after");
    const grown = after.content !== "none" && after.position === "absolute";
    const width = grown ? Math.max(box.width, Number.parseFloat(after.width) || 0) : box.width;
    const height = grown ? Math.max(box.height, Number.parseFloat(after.height) || 0) : box.height;
    if (Math.min(width, height) < MIN_TARGET) small.push(`${name(element)} ${Math.round(width)}×${Math.round(height)}`);
  }

  const zooming = [...document.querySelectorAll("input, select, textarea, [contenteditable=true]")]
    .filter((field) => !/checkbox|radio|range|color|file|hidden/.test(field.type ?? "") && visible(field))
    .filter((field) => Number.parseFloat(getComputedStyle(field).fontSize) < 16)
    .map((field) => `${name(field)} ${getComputedStyle(field).fontSize}`);

  return {
    sideways: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    clipped: clipped.map(
      (item) => `${name(item.element)} +${item.by}px .${String(item.element.className).slice(0, 80)}`,
    ),
    small,
    zooming,
  };
}
