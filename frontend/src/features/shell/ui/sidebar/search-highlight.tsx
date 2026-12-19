import type { ReactNode } from "react";

import { highlightPattern } from "@/lib/search/highlight";

/** The person's words in a result, highlighted without turning their text into HTML. */
export function Highlight({ text, query }: { text: string; query: string }): ReactNode {
  const pattern = highlightPattern(query);
  if (pattern === null) return text;
  return (
    <>
      {text.split(pattern).map((part, index) =>
        index % 2 === 1 ? (
          <mark key={`${index}:${part}`} className="rounded-sm bg-primary/20 px-0.5 text-foreground">
            {part}
          </mark>
        ) : (
          part
        ),
      )}
    </>
  );
}
