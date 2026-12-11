"use client";

import { useState, useTransition } from "react";

import { toast } from "sonner";
import { useFormatter, useTranslations } from "use-intl";

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { LOGIN_PATH } from "@/features/identity/domain/next-path";
import { deleteMyAccount } from "@/features/identity/model/account-deletion";
import { apiErrorDescription } from "@/lib/api/error-description";
import { useRouter } from "@/lib/navigation";

import { SettingsGroup, SettingsRow } from "../settings-row";
import { ConfirmEmailField } from "./confirm-email-field";
import { ConfirmPasswordField } from "./confirm-password-field";

/** Пароль, который просит сервер, когда вход был давно: null — пока не просил. */
type Reauthentication = { password: string; wrong: boolean } | null;

/**
 * Последнее в Account: удалить всё. Адрес набирается заново; удаление назначается на 7 дней, вход в это время его
 * отменяет. Если вход был давно, сервер просит пароль аккаунта — прямо в этом окне.
 */
export function DeleteAccount({ email }: { email: string }) {
  const t = useTranslations("settings");
  const common = useTranslations("common");
  const format = useFormatter();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [mismatch, setMismatch] = useState(false);
  const [reauthentication, setReauthentication] = useState<Reauthentication>(null);
  const [pending, startTransition] = useTransition();
  const matches = typed.trim().toLowerCase() === email.toLowerCase();
  const ready = matches && (reauthentication === null || reauthentication.password.length > 0);

  const remove = () =>
    startTransition(async () => {
      const outcome = await deleteMyAccount(typed.trim(), reauthentication === null ? null : reauthentication.password);
      if (outcome.kind === "scheduled") {
        const date = format.dateTime(new Date(outcome.eraseAt), "long");
        toast.success(t("deleteAccount.scheduled", { date }));
        router.replace(LOGIN_PATH);
      } else if (outcome.kind === "mismatch") setMismatch(true);
      else if (outcome.kind === "reauthenticate") setReauthentication({ password: "", wrong: false });
      else if (outcome.kind === "wrong-password") setReauthentication({ password: "", wrong: true });
      else toast.error(t("deleteAccount.failed"), { description: apiErrorDescription(outcome.error) });
    });

  const reset = (next: boolean) => {
    setOpen(next);
    if (next) return;
    setTyped("");
    setReauthentication(null);
    setMismatch(false);
  };

  return (
    <SettingsGroup title={t("deleteAccount.group")}>
      <SettingsRow title={t("deleteAccount.title")} description={t("deleteAccount.description")}>
        <Button variant="destructive" onClick={() => setOpen(true)}>
          {t("deleteAccount.title")}
        </Button>
      </SettingsRow>
      <AlertDialog open={open} onOpenChange={reset}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t("deleteAccount.confirmTitle")}</AlertDialogTitle>
            <AlertDialogDescription>
              {reauthentication === null ? t("deleteAccount.confirmDescription") : t("deleteAccount.reauthenticate")}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <ConfirmEmailField email={email} value={typed} mismatch={mismatch} onChange={setTyped} />
          {reauthentication === null ? null : (
            <ConfirmPasswordField
              value={reauthentication.password}
              wrong={reauthentication.wrong}
              onChange={(password) => setReauthentication({ password, wrong: false })}
            />
          )}
          <AlertDialogFooter>
            <AlertDialogCancel>{common("actions.cancel")}</AlertDialogCancel>
            <Button variant="destructive" disabled={!ready || pending} onClick={remove}>
              {pending ? <Spinner data-icon="inline-start" /> : null}
              {t("deleteAccount.title")}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </SettingsGroup>
  );
}
