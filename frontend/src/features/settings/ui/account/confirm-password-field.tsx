"use client";

import { useTranslations } from "use-intl";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

/** Пароль аккаунта, когда вход был давно: сервер сверяет его вместе с просьбой удалить. */
export function ConfirmPasswordField({
  value,
  wrong,
  onChange,
}: {
  value: string;
  wrong: boolean;
  onChange: (value: string) => void;
}) {
  const t = useTranslations("settings");
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor="delete-confirm-password">{t("deleteAccount.passwordLabel")}</Label>
      <Input
        id="delete-confirm-password"
        type="password"
        autoComplete="current-password"
        autoFocus
        aria-invalid={wrong}
        value={value}
        onChange={(event) => onChange(event.currentTarget.value)}
      />
      {wrong ? <p className="text-destructive text-sm">{t("deleteAccount.wrongPassword")}</p> : null}
    </div>
  );
}
