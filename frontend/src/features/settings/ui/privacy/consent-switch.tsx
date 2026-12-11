"use client";

import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Switch } from "@/components/ui/switch";
import type { Me } from "@/features/identity/domain/session";
import { type ConsentsPatch, saveConsents } from "@/features/identity/model/profile";
import { apiErrorDescription } from "@/lib/api/error-description";

import { SettingsRow } from "../settings-row";

type ConsentKind = keyof ConsentsPatch & keyof Me["consents"];

/** Согласие, которое человек меняет сам; сохраняется сразу. */
export function ConsentSwitch({
  me,
  kind,
  title,
  description,
}: {
  me: Me;
  kind: ConsentKind;
  title: string;
  description: string;
}) {
  const words = useTranslations("settings");
  const id = `consent-${kind}`;

  const save = (value: boolean) =>
    saveConsents({ [kind]: value }).catch((error: unknown) =>
      toast.error(words("saveFailed"), { description: apiErrorDescription(error) }),
    );

  return (
    <SettingsRow title={title} description={description} htmlFor={id}>
      <Switch id={id} checked={me.consents[kind]} onCheckedChange={(value) => void save(value)} />
    </SettingsRow>
  );
}
