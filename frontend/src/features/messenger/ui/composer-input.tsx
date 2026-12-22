import type { ComponentProps } from "react";

/** The growing textarea inside the composer's rounded field. */
export function ComposerInput(props: Omit<ComponentProps<"textarea">, "className" | "rows">) {
  return (
    <textarea
      rows={1}
      name="message"
      autoComplete="off"
      dir="auto"
      aria-label="Сообщение"
      // 16px на телефоне: меньше — и iOS приближает страницу при вводе.
      className="max-h-40 min-h-9 min-w-0 flex-1 resize-none overscroll-contain bg-transparent px-1 py-2 text-base leading-5 outline-none placeholder:text-muted-foreground md:text-sm"
      {...props}
    />
  );
}
