import { TriangleAlert } from "lucide-react";
import { useTranslations } from "use-intl";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

import type { Mailbox } from "../domain/types";

/** Ящик не готов или сервер отверг пароль: человек видит причину, а не пустой список. */
export function MailboxNotice({ mailbox }: { mailbox: Mailbox | undefined }) {
  const t = useTranslations("mail.mailbox");
  if (!mailbox || mailbox.status === "ready") return null;
  const code = mailbox.last_error ?? "unknown";
  return (
    <Alert variant="destructive" className="m-2 w-auto">
      <TriangleAlert />
      <AlertTitle>{t(mailbox.status === "provisioning" ? "provisioning" : "failed")}</AlertTitle>
      <AlertDescription>{t("reason", { code })}</AlertDescription>
    </Alert>
  );
}
