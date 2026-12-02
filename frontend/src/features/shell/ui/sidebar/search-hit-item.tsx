import { CommandItem } from "@/components/ui/command";

import type { GlobalHit } from "../../model/search/types";
import { Highlight } from "./search-highlight";
import { SOURCE_ICONS } from "./search-source-meta";

/** One found thing: where it lives, what matched and where the link opens it. */
export function SearchHitItem({
  hit,
  query,
  onSelect,
}: {
  hit: GlobalHit;
  query: string;
  onSelect: (href: string) => void;
}) {
  const Icon = SOURCE_ICONS[hit.source];
  return (
    <CommandItem
      value={`${hit.source}:${hit.id}`}
      onSelect={() => onSelect(hit.href)}
      className="items-start gap-2.5 px-2 py-2"
    >
      <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-md bg-muted text-muted-foreground">
        <Icon className="size-4" aria-hidden="true" />
      </span>
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="truncate font-medium">
          <Highlight text={hit.title} query={query} />
        </span>
        {hit.snippet ? (
          <span className="line-clamp-2 text-muted-foreground text-xs leading-snug">
            <Highlight text={hit.snippet} query={query} />
          </span>
        ) : null}
        {hit.subtitle ? <span className="truncate text-muted-foreground text-xs">{hit.subtitle}</span> : null}
      </span>
    </CommandItem>
  );
}
