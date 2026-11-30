"use client";

import { useFormatter, useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";

import { isJobTitle } from "../../domain/team";
import { SettingsGroup } from "../settings-row";

interface PendingInvitation {
  id: string;
  email: string;
  job_title: string;
  expires_at: string;
}

/** Settings › Team: the pending e-mail invitations and their revoke buttons. */
export function InvitationsGroup({
  pending,
  revoking,
  onRevoke,
}: {
  pending: PendingInvitation[];
  revoking: boolean;
  onRevoke: (id: string) => void;
}) {
  const t = useTranslations("settingsTeam");
  const format = useFormatter();

  return (
    <SettingsGroup title={t("invitations")}>
      <p className="py-4 text-muted-foreground text-sm">{t("invitationsHint")}</p>
      {pending.length === 0 ? (
        <p className="pb-4 text-muted-foreground text-sm">{t("noInvitations")}</p>
      ) : (
        <ul className="divide-y">
          {pending.map((invitation) => (
            <li key={invitation.id} className="flex items-center gap-3 py-3">
              <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="truncate font-medium text-sm" dir="ltr">
                  {invitation.email}
                </span>
                <span className="text-muted-foreground text-xs">
                  {t(`jobTitles.${isJobTitle(invitation.job_title) ? invitation.job_title : "sales"}`)} ·{" "}
                  {t("expires", { date: format.dateTime(new Date(invitation.expires_at), { dateStyle: "medium" }) })}
                </span>
              </span>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={revoking}
                onClick={() => onRevoke(invitation.id)}
              >
                {t("revoke")}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </SettingsGroup>
  );
}
