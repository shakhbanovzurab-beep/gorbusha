import { BookmarkPlus, Check, ChevronDown, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { DropdownMenuItem, DropdownMenuSeparator } from "@/components/ui/dropdown-menu-items";

import type { SavedView } from "../model/views-store";

/** Saved catalogue views: pick one, save the current filters or delete a custom one. */
export function CatalogViewsMenu({
  views,
  activeViewId,
  onViewChange,
  onCustomView,
  onSaveView,
  onDeleteView,
}: {
  views: SavedView[];
  activeViewId: string | null;
  onViewChange: (id: string) => void;
  onCustomView: () => void;
  onSaveView: () => void;
  onDeleteView: (id: string) => void;
}) {
  const currentView = views.find((view) => view.id === activeViewId);

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="max-w-52 justify-between gap-2"
          aria-label="Сохранённые представления"
        >
          <span className="truncate">{currentView?.name ?? "Свои фильтры"}</span>
          <ChevronDown className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-64">
        <DropdownMenuItem onSelect={onCustomView}>
          {activeViewId === null ? <Check className="size-4" aria-hidden="true" /> : null}
          Свои фильтры
        </DropdownMenuItem>
        {views.length > 0 ? <DropdownMenuSeparator /> : null}
        {views.map((view) => (
          <div key={view.id} className="flex items-center gap-0.5">
            <DropdownMenuItem className="min-w-0 flex-1" onSelect={() => onViewChange(view.id)}>
              {view.id === activeViewId ? <Check className="size-4 shrink-0" aria-hidden="true" /> : null}
              <span className="truncate">{view.name}</span>
            </DropdownMenuItem>
            {view.system ? null : (
              <DropdownMenuItem
                variant="destructive"
                className="shrink-0 px-1.5"
                aria-label={`Удалить представление «${view.name}»`}
                onSelect={() => onDeleteView(view.id)}
              >
                <Trash2 />
              </DropdownMenuItem>
            )}
          </div>
        ))}
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={onSaveView}>
          <BookmarkPlus className="size-4" aria-hidden="true" />
          Сохранить текущее представление
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
