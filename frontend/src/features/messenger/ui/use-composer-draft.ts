"use client";

import { useEffect, useRef, useState } from "react";

import type { MessageContent } from "../domain/types";

type SendMessage = (content: MessageContent, options?: { onFailed?: () => void }) => void;

/** The composer's text field: its value, the caret, the growing height and emoji insertion. */
export function useComposerDraft(onSend: SendMessage) {
  const [text, setText] = useState("");
  const caret = useRef(0);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const element = textareaRef.current;
    if (!element) return;
    element.style.height = "0px";
    element.style.height = `${Math.min(element.scrollHeight, 144)}px`;
  }, [text]);

  const changeText = (value: string, nextCaret: number) => {
    setText(value);
    caret.current = nextCaret;
  };

  const setCaret = (nextCaret: number) => {
    caret.current = nextCaret;
  };

  const sendText = () => {
    const value = text.trim();
    if (!value) return;
    onSend({ kind: "text", text: value });
    setText("");
    caret.current = 0;
    textareaRef.current?.focus();
  };

  const insertEmoji = (emoji: string) => {
    const start = Math.min(caret.current, text.length);
    const next = `${text.slice(0, start)}${emoji}${text.slice(start)}`;
    const cursor = start + emoji.length;
    setText(next);
    caret.current = cursor;
    textareaRef.current?.setSelectionRange(cursor, cursor);
  };

  return { text, textareaRef, sendText, insertEmoji, changeText, setCaret };
}
