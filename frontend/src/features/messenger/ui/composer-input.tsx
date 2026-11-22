import type { RefObject } from "react";

import { EmojiPicker } from "./emoji-picker";

/** The growing textarea and its emoji button, inside the composer's rounded field. */
export function ComposerInput({
  value,
  textareaRef,
  placeholder,
  onChange,
  onSelect,
  onKeyDown,
  onPickEmoji,
}: {
  value: string;
  textareaRef: RefObject<HTMLTextAreaElement | null>;
  placeholder: string;
  onChange: (value: string, caret: number) => void;
  onSelect: (caret: number) => void;
  onKeyDown: (event: React.KeyboardEvent<HTMLTextAreaElement>) => void;
  onPickEmoji: (emoji: string) => void;
}) {
  return (
    <>
      <textarea
        ref={textareaRef}
        rows={1}
        value={value}
        onChange={(event) => onChange(event.target.value, event.target.selectionStart)}
        onSelect={(event) => onSelect(event.currentTarget.selectionStart)}
        onKeyDown={onKeyDown}
        placeholder={placeholder}
        aria-label="Сообщение"
        className="max-h-36 min-h-9 flex-1 resize-none bg-transparent px-1 py-2 text-sm outline-none placeholder:text-muted-foreground"
      />
      <EmojiPicker onPick={onPickEmoji} />
    </>
  );
}
