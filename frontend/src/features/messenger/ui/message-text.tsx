import { cn } from "cn";

import { emojiScale } from "../domain/emoji";
import { splitLinks } from "../domain/links";

/** Текст сообщения или подпись: переносы сохраняются, адреса открываются в новой вкладке. */
export function MessageText({ text, className }: { text: string; className?: string }) {
  return (
    <p
      className={cn("me-auto min-w-0 whitespace-pre-wrap break-words px-0.5 [overflow-wrap:anywhere]", className)}
      dir="auto"
    >
      {splitLinks(text).map((part) =>
        part.href ? (
          <a
            key={part.at}
            href={part.href}
            target="_blank"
            rel="noopener noreferrer nofollow"
            className="underline underline-offset-2 hover:no-underline focus-visible:rounded focus-visible:outline-2"
          >
            {part.text}
          </a>
        ) : (
          part.text
        ),
      )}
    </p>
  );
}

/** Одни эмодзи (до трёх) рисуются крупно. */
export function TextMessage({ text }: { text: string }) {
  const scale = emojiScale(text);
  return (
    <MessageText
      text={text}
      className={cn(scale === "large" && "text-6xl leading-none", scale === "medium" && "text-4xl leading-tight")}
    />
  );
}
