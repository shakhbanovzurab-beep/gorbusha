"use client";

import { Copy } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Field, FieldContent } from "@/components/ui/field";
import { FieldDescription, FieldLabel } from "@/components/ui/field-text";
import { Label } from "@/components/ui/label";
import { PopoverDescription, PopoverHeader, PopoverTitle } from "@/components/ui/popover";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";

import {
  expiryDays,
  SHARE_EXPIRIES,
  type ShareExpiry,
  type ShareLink,
  type ShareLinkSettings,
} from "../domain/share-link";

const TOGGLES = ["showTranscript", "showNames", "allowComments"] as const;

interface ShareLinkSettingsViewProps {
  readonly url: string;
  readonly link: ShareLink | null;
  readonly checked: boolean;
  readonly busy: boolean;
  readonly onToggle: (on: boolean) => void;
  readonly onChange: (patch: Partial<ShareLinkSettings>) => void;
  readonly onCopy: () => void;
}

/** Что видно в поповере ссылки: включение, адрес и то, что увидят читатели. */
export function ShareLinkSettingsView({
  url,
  link,
  checked,
  busy,
  onToggle,
  onChange,
  onCopy,
}: ShareLinkSettingsViewProps) {
  const t = useTranslations("notesShare");
  const common = useTranslations("common");
  const format = useFormatter();
  const expiryLabel = (expiry: ShareExpiry) => {
    const days = expiryDays(expiry);
    return days === null ? t("panel.never") : t("panel.days", { count: days });
  };
  const toggleDescription = (toggle: (typeof TOGGLES)[number]) =>
    toggle === "showNames"
      ? t("panel.toggles.showNames.description", {
          first: t("panel.speaker", { order: 1 }),
          second: t("panel.speaker", { order: 2 }),
        })
      : t(`panel.toggles.${toggle}.description`);

  return (
    <div className="flex flex-col gap-4 p-4">
      <PopoverHeader>
        <PopoverTitle>{t("panel.title")}</PopoverTitle>
        <PopoverDescription className="text-xs">{t("panel.anyoneHint")}</PopoverDescription>
      </PopoverHeader>
      <Field orientation="horizontal" className="items-center">
        <FieldContent>
          <FieldLabel htmlFor="share-link-on">{t("panel.anyone")}</FieldLabel>
        </FieldContent>
        <Switch id="share-link-on" checked={checked} disabled={busy} onCheckedChange={onToggle} />
      </Field>
      {link ? (
        <>
          <div className="flex items-center gap-1 rounded-lg border bg-muted/30 p-1 ps-2.5">
            {/* An address reads left to right in every language. */}
            <span dir="ltr" className="min-w-0 flex-1 truncate font-mono text-xs" title={url}>
              {url}
            </span>
            <Button
              variant="ghost"
              size="icon-xs"
              className="shrink-0"
              aria-label={common("actions.copyLink")}
              title={common("actions.copyLink")}
              onClick={onCopy}
            >
              <Copy />
            </Button>
          </div>
          <div className="flex flex-col gap-3">
            {TOGGLES.map((toggle) => (
              <Field key={toggle} orientation="horizontal">
                <FieldContent>
                  <FieldLabel htmlFor={`share-${toggle}`}>{t(`panel.toggles.${toggle}.label`)}</FieldLabel>
                  <FieldDescription className="text-xs">{toggleDescription(toggle)}</FieldDescription>
                </FieldContent>
                <Switch
                  id={`share-${toggle}`}
                  checked={link.settings[toggle]}
                  disabled={busy}
                  onCheckedChange={(value) => onChange({ [toggle]: value })}
                />
              </Field>
            ))}
            <div className="flex items-center justify-between gap-3">
              <Label htmlFor="share-expiry" className="text-sm">
                {t("panel.expires")}
              </Label>
              <Select
                value={link.settings.expiry}
                disabled={busy}
                onValueChange={(value) => onChange({ expiry: value as ShareExpiry })}
              >
                <SelectTrigger id="share-expiry" size="sm" className="w-36">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {SHARE_EXPIRIES.map((expiry) => (
                      <SelectItem key={expiry} value={expiry}>
                        {expiryLabel(expiry)}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </div>
            <p className="text-muted-foreground text-xs">
              {link.expiresAt
                ? t("panel.stopsOn", { date: format.dateTime(new Date(link.expiresAt), "shortDateTime") })
                : t("panel.keepsWorking")}
            </p>
          </div>
        </>
      ) : null}
    </div>
  );
}
