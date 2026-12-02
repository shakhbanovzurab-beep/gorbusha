import * as React from "react";

import { CommandGroup, CommandItem, CommandSeparator } from "@/components/ui/command";

import { groupBy, type SearchItem } from "./search-pages";

/** The sidebar's own pages, grouped exactly as the navigation groups them. */
export function SearchPageGroups({ items, onSelect }: { items: SearchItem[]; onSelect: (item: SearchItem) => void }) {
  return (
    <>
      {groupBy(items).map(({ group, items: groupItems }, index) => (
        <React.Fragment key={group}>
          {index > 0 && <CommandSeparator />}
          <CommandGroup heading={group}>
            {groupItems.map((item) => (
              <CommandItem
                disabled={item.disabled}
                key={`${group}-${item.id}`}
                value={`${item.group} ${item.label}`}
                onSelect={() => onSelect(item)}
              >
                <span className="flex min-w-0 items-center gap-2">
                  {item.icon && <item.icon />}
                  <span className="truncate">{item.label}</span>
                </span>
              </CommandItem>
            ))}
          </CommandGroup>
        </React.Fragment>
      ))}
    </>
  );
}
