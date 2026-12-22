"use client";

import { useState } from "react";

import { cn } from "cn";
import { Plus } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import { ContextMenuTrigger } from "@/components/context-menu-trigger";
import { ContextMenu, ContextMenuContent } from "@/components/ui/context-menu";
import { ContextMenuItem } from "@/components/ui/context-menu-items";
import { SidebarMenu, SidebarMenuBadge, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar-menu";
import { SidebarGroup, SidebarGroupAction, SidebarGroupLabel } from "@/components/ui/sidebar-sections";

import { LABEL_DOT } from "../../domain/places";
import type { LabelColor, MailLabel } from "../../domain/types";
import { mailRoute, useMailPlace } from "../../model/mail-route";
import { useLabels } from "../../model/queries";
import { useOrganizing } from "../../model/use-organizing";
import { LabelDialog, type LabelRequest } from "./label-dialog";

/** Метки аккаунта: цвет, счётчик непрочитанных, правка и удаление из контекстного меню. */
export function SidebarLabels() {
  const t = useTranslations("mail.labels");
  const labels = useLabels();
  const organizing = useOrganizing();
  const panels = useTranslations("mailPanels");
  const [request, setRequest] = useState<LabelRequest | null>(null);

  const create = () =>
    setRequest({
      title: t("create"),
      submitLabel: panels("labelDialog.add"),
      name: "",
      color: "blue",
      onSubmit: (name, color) => organizing.createLabel(name, color),
    });

  return (
    <SidebarGroup className="group-data-[state=collapsed]:hidden">
      <SidebarGroupLabel className="font-normal text-sm">{t("title")}</SidebarGroupLabel>
      <SidebarGroupAction onClick={create} aria-label={t("create")} title={t("create")}>
        <Plus />
      </SidebarGroupAction>
      <SidebarMenu className="gap-0.5">
        {(labels.data ?? []).map((label) => (
          <LabelItem
            key={label.id}
            label={label}
            onEdit={() =>
              setRequest({
                title: t("edit"),
                submitLabel: panels("labelDialog.save"),
                name: label.name,
                color: label.color as LabelColor,
                onSubmit: (name, color) => organizing.editLabel(label.id, name, color),
              })
            }
            onDelete={() => void organizing.deleteLabel(label.id)}
          />
        ))}
        {labels.data?.length === 0 ? <p className="px-2 text-muted-foreground text-xs">{t("empty")}</p> : null}
      </SidebarMenu>
      <LabelDialog request={request} onClose={() => setRequest(null)} />
    </SidebarGroup>
  );
}

function LabelItem({ label, onEdit, onDelete }: { label: MailLabel; onEdit: () => void; onDelete: () => void }) {
  const t = useTranslations("mail.labels");
  const format = useFormatter();
  const place = useMailPlace();
  const active = place.kind === "label" && place.labelId === label.id;
  return (
    <ContextMenu>
      <ContextMenuTrigger asChild>
        <SidebarMenuItem>
          <SidebarMenuButton
            className={label.unread > 0 ? "pe-13" : undefined}
            isActive={active}
            onClick={() => mailRoute.go({ kind: "label", labelId: label.id })}
          >
            <span className={cn("ms-0.5 size-2.5 shrink-0 rounded-full", LABEL_DOT[label.color as LabelColor])} />
            <span dir="auto" className="truncate text-sm">
              {label.name}
            </span>
          </SidebarMenuButton>
          {label.unread > 0 ? (
            <SidebarMenuBadge className="tabular-nums">{format.number(label.unread)}</SidebarMenuBadge>
          ) : null}
        </SidebarMenuItem>
      </ContextMenuTrigger>
      <ContextMenuContent>
        <ContextMenuItem onSelect={onEdit}>{t("edit")}</ContextMenuItem>
        <ContextMenuItem variant="destructive" onSelect={onDelete}>
          {t("delete")}
        </ContextMenuItem>
      </ContextMenuContent>
    </ContextMenu>
  );
}
