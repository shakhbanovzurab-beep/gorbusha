"use client";

import { useState } from "react";

import { cn } from "cn";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Field, FieldGroup } from "@/components/ui/field";
import { FieldLabel } from "@/components/ui/field-text";
import { Input } from "@/components/ui/input";

import { LABEL_TEXT } from "../../domain/places";
import type { FolderLooks, MailFolder } from "../../domain/types";
import { FOLDER_ICONS } from "./folder-icons";
import { IconAndColorFields, ParentField } from "./folder-looks-fields";

export type FolderRequest = {
  /** Новая папка выбирает, куда вложиться; существующая меняет имя, иконку, цвет и родителя. */
  mode: "create" | "edit";
  /** Папки, в которые нельзя вложить: сама папка и всё внутри неё. */
  exclude?: ReadonlySet<string>;
  looks: FolderLooks;
  onSubmit: (looks: FolderLooks) => void;
};

/** Создание и правка папки: крупная иконка, иконка и цвет, название, родитель и одна кнопка во всю ширину. */
export function FolderDialog({
  request,
  parents,
  onClose,
}: {
  request: FolderRequest | null;
  parents: readonly { folder: MailFolder; depth: number }[];
  onClose: () => void;
}) {
  return (
    <Dialog open={request !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent className="sm:max-w-md">
        {request ? <FolderForm request={request} parents={parents} onClose={onClose} /> : null}
      </DialogContent>
    </Dialog>
  );
}

function FolderForm({
  request,
  parents,
  onClose,
}: {
  request: FolderRequest;
  parents: readonly { folder: MailFolder; depth: number }[];
  onClose: () => void;
}) {
  const t = useTranslations("mailPanels.folderDialog");
  const [looks, setLooks] = useState<FolderLooks>(request.looks);
  const Icon = FOLDER_ICONS[looks.icon];
  const creating = request.mode === "create";

  return (
    <form
      className="flex flex-col gap-5"
      onSubmit={(event) => {
        event.preventDefault();
        const name = looks.name.trim();
        if (!name) return;
        request.onSubmit({ ...looks, name });
        onClose();
      }}
    >
      <DialogHeader className="items-center gap-3 text-center">
        <span className="flex size-16 items-center justify-center rounded-2xl bg-muted">
          <Icon className={cn("size-9", LABEL_TEXT[looks.color])} aria-hidden />
        </span>
        <DialogTitle className="text-xl">{creating ? t("create") : t("edit")}</DialogTitle>
      </DialogHeader>
      <FieldGroup>
        <IconAndColorFields
          icon={looks.icon}
          color={looks.color}
          onIcon={(icon) => setLooks((current) => ({ ...current, icon }))}
          onColor={(color) => setLooks((current) => ({ ...current, color }))}
        />
        <Field>
          <FieldLabel htmlFor="mail-folder-name">{t("name")}</FieldLabel>
          <Input
            id="mail-folder-name"
            value={looks.name}
            onChange={(event) => setLooks((current) => ({ ...current, name: event.currentTarget.value }))}
            maxLength={100}
            required
            autoComplete="off"
            dir="auto"
          />
        </Field>
        <ParentField
          value={looks.parentId}
          folders={request.exclude ? parents.filter(({ folder }) => !request.exclude?.has(folder.id)) : parents}
          onChange={(parentId) => setLooks((current) => ({ ...current, parentId }))}
        />
      </FieldGroup>
      <Button type="submit" size="lg" className="w-full" disabled={!looks.name.trim()}>
        {creating ? t("submitCreate") : t("submitEdit")}
      </Button>
    </form>
  );
}
