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
