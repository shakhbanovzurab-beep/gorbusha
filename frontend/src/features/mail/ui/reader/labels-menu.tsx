"use client";

import { Tag } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { DropdownMenuCheckboxItem, DropdownMenuItem } from "@/components/ui/dropdown-menu-items";

import type { MailDetail } from "../../domain/types";
import { useLabels } from "../../model/queries";
import { useMailActions } from "../../model/use-mail-actions";

/** Метки открытого письма: галочки ставят и снимают их сразу. */
export function LabelsMenu({ message }: { message: MailDetail }) {
  const t = useTranslations("mail.actions");
  const labels = useLabels();
  const actions = useMailActions();
  const own = new Set(message.labels);
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label={t("label")} title={t("label")}>
          <Tag />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuGroup>
          {(labels.data ?? []).map((label) => (
            <DropdownMenuCheckboxItem
              key={label.id}
              checked={own.has(label.id)}
              onCheckedChange={(on) => void actions.label(label.id, [message.id], on)}
            >
              <span dir="auto">{label.name}</span>
            </DropdownMenuCheckboxItem>
          ))}
          {labels.data?.length === 0 ? <DropdownMenuItem disabled>{t("noLabels")}</DropdownMenuItem> : null}
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
