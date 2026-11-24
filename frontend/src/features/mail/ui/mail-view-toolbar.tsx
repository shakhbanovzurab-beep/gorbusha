"use client";

import { Archive, ChevronLeft, ChevronRight, Pin, PinOff, Reply, Trash2, X } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

import type { Mail } from "../domain/mail";
import { mailActions } from "../model/mail-store";
import { useMailCommands } from "../model/use-mail-actions";
import { MailToolbarMore } from "./mail-toolbar-more";
import { reviewDraft } from "./review-draft";

type MailViewToolbarProps = {
  mail: Mail | null;
  onClose: () => void;
  onPrev: () => void;
  onNext: () => void;
  canPrev: boolean;
  canNext: boolean;
};

/** Actions above an open email: close, previous/next, pin, archive, reply, more, trash. */
export function MailViewToolbar({ mail, onClose, onPrev, onNext, canPrev, canNext }: MailViewToolbarProps) {
  const t = useTranslations("mail");
  const commands = useMailCommands();

  const focusReply = () => {
    if (!mail) return;
    const quick = document.getElementById(`mail-reply-${mail.id}`);
    if (quick) {
      quick.focus();
      return;
    }
    reviewDraft(mail.id);
  };

  return (
    <div className="flex items-center">
      <div className="flex items-center gap-2">
        <Tooltip>
          <TooltipTrigger asChild>
            <Button variant="ghost" size="icon-sm" aria-label={t("toolbar.close")} onClick={onClose}>
              <X />
            </Button>
          </TooltipTrigger>
          <TooltipContent>{t("toolbar.close")}</TooltipContent>
        </Tooltip>
        <Separator className="h-4 data-vertical:self-center" orientation="vertical" />
        <div className="flex items-center gap-0">
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label={t("toolbar.previous")}
                disabled={!mail || !canPrev}
                onClick={onPrev}
              >
                <ChevronLeft className="rtl:-scale-x-100" />
              </Button>
            </TooltipTrigger>
            <TooltipContent>{t("toolbar.previous")}</TooltipContent>
          </Tooltip>
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label={t("toolbar.next")}
                disabled={!mail || !canNext}
                onClick={onNext}
              >
                <ChevronRight className="rtl:-scale-x-100" />
              </Button>
            </TooltipTrigger>
            <TooltipContent>{t("toolbar.next")}</TooltipContent>
          </Tooltip>
        </div>
      </div>

      <div className="ms-auto flex items-center gap-2">
        <Tooltip>
          <TooltipTrigger asChild>
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label={mail?.isPinned ? t("menu.unpin") : t("toolbar.pin")}
              disabled={!mail}
              onClick={() => mail && mailActions.togglePinned(mail.id)}
            >
              {mail?.isPinned ? <PinOff /> : <Pin />}
            </Button>
          </TooltipTrigger>
          <TooltipContent>{mail?.isPinned ? t("menu.unpin") : t("toolbar.pin")}</TooltipContent>
        </Tooltip>
        <Tooltip>
          <TooltipTrigger asChild>
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label={t("menu.archive")}
              disabled={!mail}
              onClick={() => mail && void commands.archive(mail).then((moved) => moved && onClose())}
            >
              <Archive />
            </Button>
          </TooltipTrigger>
          <TooltipContent>{t("menu.archive")}</TooltipContent>
        </Tooltip>
        <Tooltip>
          <TooltipTrigger asChild>
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label={t("toolbar.reply")}
              disabled={!mail}
              onClick={focusReply}
            >
              <Reply className="rtl:-scale-x-100" />
            </Button>
          </TooltipTrigger>
          <TooltipContent>{t("toolbar.reply")}</TooltipContent>
        </Tooltip>
        <MailToolbarMore mail={mail} />
        <Separator className="h-4 data-vertical:self-center" orientation="vertical" />
        <Tooltip>
          <TooltipTrigger asChild>
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label={t("menu.trash")}
              disabled={!mail}
              onClick={() => mail && void commands.trash(mail).then((moved) => moved && onClose())}
            >
              <Trash2 className="text-destructive" />
            </Button>
          </TooltipTrigger>
          <TooltipContent>{t("menu.trash")}</TooltipContent>
        </Tooltip>
      </div>
    </div>
  );
}
