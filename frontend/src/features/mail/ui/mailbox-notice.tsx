"use client";

import { useState } from "react";

import { useQueryClient } from "@tanstack/react-query";
import { RotateCw, TriangleAlert } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";

import type { Mailbox } from "../domain/types";
import { retryMailbox } from "../model/mail-commands";
import { mailKeys } from "../model/queries";

/** Причины, которые кабинет объясняет словами; остальные показываются кодом. */
const KNOWN = [
  "mailbox_missing",
  "mailbox_name_unavailable",
  "provider_no_funds",
  "mailbox_auth_failed",
  "provider_error",
  "provider_unreachable",
  "provider_busy",
  "provider_refused",
  "provider_unavailable",
  "provision_failed",
  "mailbox_taken",
] as const;
type KnownReason = (typeof KNOWN)[number];
const isKnown = (code: string): code is KnownReason => (KNOWN as readonly string[]).includes(code);

/** Ящик не готов или провайдер его потерял: человек видит причину и может создать ящик заново одной кнопкой. */
export function MailboxNotice({ mailbox }: { mailbox: Mailbox | undefined }) {
  const t = useTranslations("mail.mailbox");
  const panels = useTranslations("mailPanels.mailbox");
  const client = useQueryClient();
  const [busy, setBusy] = useState(false);
  if (!mailbox || mailbox.status === "ready") return null;
  const code = mailbox.last_error ?? "unknown";
  const failed = mailbox.status === "failed";
  const reason = isKnown(code) ? panels(`reasons.${code}`) : panels("unknown", { code });

  const retry = () => {
    setBusy(true);
    retryMailbox()
      .then(() => client.invalidateQueries({ queryKey: mailKeys.all() }))
      .catch(() => toast.error(panels("retryFailed")))
      .finally(() => setBusy(false));
  };

  return (
    <Alert variant={failed ? "destructive" : "default"} className="m-2 w-auto">
      <TriangleAlert />
      <AlertTitle>{t(failed ? "failed" : "provisioning")}</AlertTitle>
      <AlertDescription>{failed ? reason : panels("wait")}</AlertDescription>
      {failed ? (
        <AlertAction>
          <Button size="sm" variant="outline" onClick={retry} disabled={busy}>
            {busy ? <Spinner data-icon="inline-start" /> : <RotateCw data-icon="inline-start" />}
            {panels("retry")}
          </Button>
        </AlertAction>
      ) : null}
    </Alert>
  );
}
