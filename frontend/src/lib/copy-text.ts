type CopyTransform = (text: string) => string;

// Слайс может изменить то, что кнопки «Скопировать» кладут в буфер (режим стримера прячет цифры), не
// импортируя ничего из общего кода и не зная его вызывающих.
let transform: CopyTransform | null = null;

/** Задать или снять преобразование копируемого текста. */
export function setCopyTransform(next: CopyTransform | null): void {
  transform = next;
}

// navigator.clipboard only exists on HTTPS (and localhost); fall back to the legacy copy command elsewhere.
export async function copyText(original: string) {
  const text = transform ? transform(original) : original;
  if (window.isSecureContext && navigator.clipboard) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.opacity = "0";
  document.body.append(textarea);
  textarea.select();
  const copied = document.execCommand("copy");
  textarea.remove();
  if (!copied) throw new Error("Copy command failed");
}

/**
 * Скопировать текст, который ещё не готов (например, ссылку, которую выдаёт сервер). Safari разрешает запись
 * в буфер только в жесте пользователя, поэтому запись начинается сразу, а текст подставляется, когда придёт.
 */
export async function copyTextWhenReady(pending: Promise<string>): Promise<void> {
  const clipboard = window.isSecureContext ? navigator.clipboard : undefined;
  if (clipboard && typeof ClipboardItem === "function" && typeof clipboard.write === "function") {
    const blob = pending.then((text) => new Blob([transform ? transform(text) : text], { type: "text/plain" }));
    await clipboard.write([new ClipboardItem({ "text/plain": blob })]);
    return;
  }
  await copyText(await pending);
}
