import type { ReactNode } from "react";

const escapeRegex = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** The person's words in a result, highlighted without turning their text into HTML. */
export function Highlight({ text, query }: { text: string; query: string }): ReactNode {
  const tokens = query
    .trim()
    .split(/\s+/)
    .filter((token) => token.length > 0)
    .map(escapeRegex);
  if (tokens.length === 0) return text;
  const pattern = new RegExp(`(${tokens.join("|")})`, "giu");
  let offset = 0;
  return (
    <>
      {text.split(pattern).map((part) => {
        const key = `${offset}:${part}`;
        offset += part.length + 1;
        return part.match(pattern) ? (
          <mark key={key} className="rounded-sm bg-primary/20 px-0.5 text-foreground">
            {part}
          </mark>
        ) : (
          part
        );
      })}
    </>
  );
}
