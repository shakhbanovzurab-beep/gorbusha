"use client";

import { ChevronDown, Download } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { DropdownMenuItem, DropdownMenuLabel, DropdownMenuShortcut } from "@/components/ui/dropdown-menu-items";

import type { MindMapFormat } from "../domain/mind-map-export";
import type { MindMapNode } from "../domain/types";
import { downloadMindMap } from "../model/mind-map-download";

const FORMATS: readonly MindMapFormat[] = ["png", "svg"];

interface MindMapDownloadMenuProps {
  readonly root: MindMapNode;
  readonly title: string;
  readonly rtl: boolean;
}

/** Скачивание интеллект-карты картинкой PNG или вектором SVG. */
export function MindMapDownloadMenu({ root, title, rtl }: MindMapDownloadMenuProps) {
  const t = useTranslations("notesNote");
  const save = (format: MindMapFormat) => {
    void downloadMindMap(root, format, { rtl, title }).catch(() => toast.error(t("mindMap.downloadFailed")));
  };
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" size="xs">
          <Download data-icon="inline-start" />
          {t("mindMap.download")}
          <ChevronDown data-icon="inline-end" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-44">
        <DropdownMenuLabel className="text-muted-foreground text-xs">{t("mindMap.downloadAs")}</DropdownMenuLabel>
        <DropdownMenuGroup>
          {FORMATS.map((format) => (
            <DropdownMenuItem key={format} onSelect={() => save(format)}>
              {t(`mindMap.${format}`)}
              <DropdownMenuShortcut dir="ltr">.{format}</DropdownMenuShortcut>
            </DropdownMenuItem>
          ))}
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
