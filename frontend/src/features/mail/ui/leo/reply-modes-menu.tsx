"use client";

import { Sparkles } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator } from "@/components/ui/dropdown-menu-items";
import { Spinner } from "@/components/ui/spinner";

import type { MailDetail, ReplyMode } from "../../domain/types";
import { useLeoMail } from "../../model/use-leo-mail";
import { LeoError } from "./leo-error";

const MODES: readonly ReplyMode[] = [
  "my_style",
  "short",
  "detailed",
  "formal",
  "friendly",
  "business",
  "softer",
  "confident",
];

/** Ответ Leo в одном из восьми режимов; готовый текст открывается в редакторе черновиком. */
export function ReplyModesMenu({ message, header }: { message: MailDetail; header: (item: MailDetail) => string }) {
  const t = useTranslations("mailAssist.leo");
  const { reply } = useLeoMail();
  return (
    <div className="flex flex-col items-end gap-1">
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="outline" disabled={reply.isPending}>
            {reply.isPending ? (
              <Spinner data-icon="inline-start" />
            ) : (
              <Sparkles data-icon="inline-start" className="text-primary" />
            )}
            {reply.isPending ? t("writing") : t("replyWithLeo")}
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-56">
          <DropdownMenuLabel>{t("replyModes")}</DropdownMenuLabel>
          <DropdownMenuSeparator />
          <DropdownMenuGroup>
            {MODES.map((mode) => (
              <DropdownMenuItem key={mode} onSelect={() => reply.mutate({ message, mode, header })}>
                {t(`modes.${mode}`)}
              </DropdownMenuItem>
            ))}
          </DropdownMenuGroup>
        </DropdownMenuContent>
      </DropdownMenu>
      {reply.isError ? <LeoError error={reply.error} /> : null}
    </div>
  );
}
