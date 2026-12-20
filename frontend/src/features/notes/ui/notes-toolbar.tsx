"use client";

import { GitCommitVertical, LayoutGrid, List } from "lucide-react";
import { useTranslations } from "use-intl";

import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { useRouter } from "@/lib/navigation";

import { buildNotesHref, type NotesView } from "../domain/notes-href";
import { useNotesBase } from "../model/notes-base";
import { FolderPills, type FolderPillsProps } from "./folder-pills";

const VIEW_OPTIONS = [
  { value: "timeline", icon: GitCommitVertical },
  { value: "grid", icon: LayoutGrid },
  { value: "list", icon: List },
] as const satisfies readonly { value: NotesView; icon: typeof List }[];

type NotesToolbarProps = FolderPillsProps;

export function NotesToolbar(folderProps: NotesToolbarProps) {
  const t = useTranslations("notes");
  const router = useRouter();
  const base = useNotesBase();
  const { view, activeFolderId } = folderProps;

  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:gap-4">
      <FolderPills {...folderProps} />
      <div className="flex shrink-0 items-center gap-2">
        <ToggleGroup
          type="single"
          variant="outline"
          spacing={0}
          value={view}
          aria-label={t("views.label")}
          onValueChange={(next) => {
            const option = VIEW_OPTIONS.find((o) => o.value === next);
            if (option)
              router.replace(buildNotesHref({ folder: activeFolderId, view: option.value, base }), {
                scroll: false,
              });
          }}
        >
          {/* On small screens the name stays for screen readers, as the item's accessible name. */}
          {VIEW_OPTIONS.map(({ value, icon: Icon }) => (
            <ToggleGroupItem key={value} value={value} className="gap-1.5 px-3">
              <Icon />
              <span className="max-sm:sr-only">{t(`views.${value}`)}</span>
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </div>
    </div>
  );
}
