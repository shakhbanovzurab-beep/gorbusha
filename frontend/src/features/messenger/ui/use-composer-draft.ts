import { useEffect, useEffectEvent, useRef, useState } from "react";

const SAVE_AFTER_MS = 400;
const TALLEST = 160;

/**
 * The composer's text field: its value, the growing height and emoji insertion. Недописанное сохраняется с
 * задержкой и при уходе из беседы, поэтому набор не трогает остальной экран.
 */
export function useComposerDraft(initial: () => string, onSave: ((text: string) => void) | null) {
  const [text, setText] = useState(initial);
  const field = useRef<HTMLTextAreaElement>(null);
  const save = useEffectEvent((value: string) => onSave?.(value));
  const flush = useEffectEvent(() => onSave?.(text));

  const measured = useRef("");
  useEffect(() => {
    const element = field.current;
    if (!element) return;
    // Сжимать поле, чтобы его измерить, — значит пересчитать раскладку всей ленты: на каждую букву это 35 мс.
    // Пока текст дописывают и он помещается, высота прежняя.
    const appended = text.length > measured.current.length && measured.current !== "";
    measured.current = text;
    if (appended && element.scrollHeight <= element.clientHeight) return;
    if (!appended) element.style.height = "0px";
    element.style.height = `${Math.min(element.scrollHeight, TALLEST)}px`;
  }, [text]);

  useEffect(() => {
    const timer = window.setTimeout(() => save(text), SAVE_AFTER_MS);
    return () => window.clearTimeout(timer);
  }, [text]);

  useEffect(() => {
    const leaving = () => flush();
    window.addEventListener("pagehide", leaving);
    return () => {
      window.removeEventListener("pagehide", leaving);
      leaving();
    };
  }, []);

  const insertEmoji = (emoji: string) => {
    const element = field.current;
    const [from, to] = [element?.selectionStart ?? text.length, element?.selectionEnd ?? text.length];
    setText(`${text.slice(0, from)}${emoji}${text.slice(to)}`);
    const cursor = from + emoji.length;
    // Курсор ставится после того, как React запишет новое значение в поле.
    requestAnimationFrame(() => element?.setSelectionRange(cursor, cursor));
  };

  return { text, setText, field, insertEmoji };
}
