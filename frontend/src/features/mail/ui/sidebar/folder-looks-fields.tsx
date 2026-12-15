"use client";

import { cn } from "cn";
import { useTranslations } from "use-intl";

import { Field } from "@/components/ui/field";
import { FieldLabel } from "@/components/ui/field-text";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import { LABEL_COLORS, LABEL_DOT, LABEL_TEXT } from "../../domain/places";
import type { FolderIcon, LabelColor, MailFolder } from "../../domain/types";
import { FOLDER_ICON_KEYS, FOLDER_ICONS } from "./folder-icons";

export const NO_PARENT = "none";

/** Иконка и цвет папки рядом, как в Timeweb. */
export function IconAndColorFields({
  icon,
  color,
  onIcon,
  onColor,
}: {
  icon: FolderIcon;
  color: LabelColor;
  onIcon: (icon: FolderIcon) => void;
  onColor: (color: LabelColor) => void;
}) {
  const t = useTranslations("mailPanels.folderDialog");
  const labels = useTranslations("mail.labels");
  return (
    <div className="grid grid-cols-2 gap-3">
      <Field>
        <FieldLabel htmlFor="mail-folder-icon">{t("icon")}</FieldLabel>
        <Select value={icon} onValueChange={(value) => onIcon(value as FolderIcon)}>
          <SelectTrigger id="mail-folder-icon" className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {FOLDER_ICON_KEYS.map((key) => {
                const Icon = FOLDER_ICONS[key];
                return (
                  <SelectItem key={key} value={key}>
                    <Icon className={LABEL_TEXT[color]} aria-hidden />
                    {t(`icons.${key}`)}
                  </SelectItem>
                );
              })}
            </SelectGroup>
          </SelectContent>
        </Select>
      </Field>
      <Field>
        <FieldLabel htmlFor="mail-folder-color">{t("color")}</FieldLabel>
        <Select value={color} onValueChange={(value) => onColor(value as LabelColor)}>
          <SelectTrigger id="mail-folder-color" className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {LABEL_COLORS.map((key) => (
                <SelectItem key={key} value={key}>
                  <span className={cn("size-3 rounded-full", LABEL_DOT[key])} aria-hidden />
                  {labels(`colors.${key}`)}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </Field>
    </div>
  );
}

/** Папка, внутрь которой кладётся новая: «Не выбрано» — на верхний уровень. */
export function ParentField({
  value,
  folders,
  onChange,
}: {
  value: string | null;
  folders: readonly { folder: MailFolder; depth: number }[];
  onChange: (parentId: string | null) => void;
}) {
  const t = useTranslations("mailPanels.folderDialog");
  return (
    <Field>
      <FieldLabel htmlFor="mail-folder-parent">{t("parent")}</FieldLabel>
      <Select value={value ?? NO_PARENT} onValueChange={(next) => onChange(next === NO_PARENT ? null : next)}>
        <SelectTrigger id="mail-folder-parent" className="w-full">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectGroup>
            <SelectItem value={NO_PARENT}>{t("noParent")}</SelectItem>
            {folders.map(({ folder, depth }) => (
              <SelectItem key={folder.id} value={folder.id}>
                <span style={{ paddingInlineStart: `${depth * 12}px` }} dir="auto" className="truncate">
                  {folder.leaf}
                </span>
              </SelectItem>
            ))}
          </SelectGroup>
        </SelectContent>
      </Select>
    </Field>
  );
}
