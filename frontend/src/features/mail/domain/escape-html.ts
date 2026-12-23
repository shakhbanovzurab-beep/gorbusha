/** Текст как содержимое или значение атрибута HTML: экранированы все пять символов разметки. */
export function escapeHtml(text: string): string {
  // Символы разметки заменены полностью, «&» первым; HTML здесь не очищается, а пишется из текста.
  // nosemgrep: javascript.audit.detect-replaceall-sanitization.detect-replaceall-sanitization
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}
