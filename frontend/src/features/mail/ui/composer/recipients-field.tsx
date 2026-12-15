"use client";

import { type KeyboardEvent, useEffect, useRef, useState } from "react";

import { X } from "lucide-react";
import { useTranslations } from "use-intl";

import { Badge } from "@/components/ui/badge";

import { parseAddresses } from "../../domain/people";

/** Адресаты чипами: Enter, запятая или уход из поля превращают ввод в адрес; неверный адрес остаётся в поле. */
export function RecipientsField({
  label,
  value,
  onChange,
  autoFocus,
}: {
  label: string;
  value: string[];
  onChange: (next: string[]) => void;
  autoFocus?: boolean;
}) {
  const t = useTranslations("mailCompose.compose");
  const [text, setText] = useState("");
  const [invalid, setInvalid] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  // Новое письмо начинается с адресата: курсор ставится в поле один раз при открытии.
  useEffect(() => {
    if (autoFocus) input.current?.focus();
  }, [autoFocus]);

  const commit = () => {
    const { valid, invalid: wrong } = parseAddresses(text);
    if (valid.length) onChange([...new Set([...value, ...valid])]);
    setText(wrong.join(", "));
    setInvalid(wrong.length > 0);
  };
  const keys = (event: KeyboardEvent<HTMLInputElement>) => {
    // Пока IME составляет слово (японский, китайский), Enter подтверждает слово, а не адрес.
    if (event.nativeEvent.isComposing) return;
    if (event.key === "Enter" || event.key === "," || event.key === ";") {
      event.preventDefault();
      commit();
    } else if (event.key === "Backspace" && !text && value.length) {
      onChange(value.slice(0, -1));
    }
  };

  return (
    <div className="flex min-h-9 flex-wrap items-center gap-1 border-b px-3 py-1" data-invalid={invalid || undefined}>
      <span className="me-1 text-muted-foreground text-sm">{label}</span>
      {value.map((address) => (
        <Badge key={address} variant="secondary" className="gap-1 font-normal" dir="ltr">
          {address}
          <button
            type="button"
            onClick={() => onChange(value.filter((item) => item !== address))}
            aria-label={t("removeRecipient", { address })}
          >
            <X className="size-3" />
          </button>
        </Badge>
      ))}
      <input
        ref={input}
        value={text}
        onChange={(event) => {
          setText(event.currentTarget.value);
          setInvalid(false);
        }}
        onKeyDown={keys}
        onBlur={commit}
        onPaste={(event) => {
          event.preventDefault();
          const pasted = parseAddresses(event.clipboardData.getData("text"));
          onChange([...new Set([...value, ...pasted.valid])]);
          setText(pasted.invalid.join(", "));
        }}
        type="email"
        multiple
        aria-label={label}
        aria-invalid={invalid}
        autoComplete="email"
        className="min-w-32 flex-1 bg-transparent py-1 text-sm outline-none aria-invalid:text-destructive"
      />
    </div>
  );
}
