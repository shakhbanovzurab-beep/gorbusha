"use client";

import { useState } from "react";

import { ChevronRight, UserPlus } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { usePanel } from "@/lib/panel-context";
import { getInitials } from "@/lib/utils";
import { portalRoleOfPanel } from "@/features/identity/domain/portal-role";

import {
  type Employee,
  isJobTitle,
  isTeamPermission,
  type JobTitle,
  TEAM_LIMIT,
} from "../../domain/team";
import { useInvitations, useTeam, useTeamActions } from "../../model/team";
import { SettingsGroup } from "../settings-row";
import { AccessTable } from "./access-table";
import { EmployeeDialog } from "./employee-dialog";
import { InviteDialog } from "./invite-dialog";
import { PositionsList } from "./positions-list";
import { SupplierMinOrder } from "./supplier-min-order";

function employeeOf(
  member: {
    membership_id: string;
    full_name: string;
    email: string | null;
    job_title: string;
    permissions: string[];
    is_owner: boolean;
    is_you: boolean;
  },
): Employee {
  return {
    id: member.membership_id,
    name: member.full_name,
    email: member.email ?? "",
    position: isJobTitle(member.job_title) ? member.job_title : "sales",
    permissions: member.permissions.filter(isTeamPermission),
    owner: member.is_owner,
    you: member.is_you,
  };
}

/**
 * Settings › Team: the account's active members, their positions and the pending e-mail invitations. The backend
 * picks the account by the panel's `X-Portal-Role`; the head is the only one who may change the team.
 */
export function TeamSection() {
  const t = useTranslations("settingsTeam");
  const format = useFormatter();
  const role = portalRoleOfPanel(usePanel());
  const team = useTeam(role);
  const canManage = team.data?.items.some((member) => member.is_you && member.job_title === "head") ?? false;
  const invitations = useInvitations(role, canManage);
  const actions = useTeamActions(role);
  const [editing, setEditing] = useState<Employee | null>(null);
  const [inviting, setInviting] = useState(false);

  if (team.isPending) return <p className="py-6 text-muted-foreground text-sm">{t("loading")}</p>;
  if (team.isError || !team.data) {
    return <p className="py-6 text-destructive text-sm">{t("loadFailed")}</p>;
  }

  const employees = team.data.items.map(employeeOf);
  const me = employees.find((employee) => employee.you);
  const canTransfer = canManage && me?.owner === true;
  const pending = invitations.data ?? [];
  const taken = employees.length + pending.length;
  const full = taken >= TEAM_LIMIT;

  return (
    <div className="flex flex-col gap-6">
      {canManage && team.data.account.kind === "supplier" ? <SupplierMinOrder role={role} value={team.data.account.supplier?.min_order ?? 0} /> : null}      <SettingsGroup title={t("employees")}>
        <div className="flex flex-wrap items-center justify-between gap-3 py-4">
          <p className="text-muted-foreground text-sm">{t("employeesHint")}</p>
          <div className="flex items-center gap-3">
            <span className="text-muted-foreground text-sm tabular-nums">
              {format.number(taken)} / {format.number(TEAM_LIMIT)}
            </span>
            {canManage ? (
              <Button type="button" size="sm" disabled={full} onClick={() => setInviting(true)}>
                <UserPlus />
                {t("invite")}
              </Button>
            ) : null}
          </div>
        </div>
        <ul className="divide-y">
          {employees.map((employee) => (
            <li key={employee.id}>
              <button
                type="button"
                onClick={() => setEditing(employee)}
                className="flex w-full items-center gap-3 py-3 text-start"
              >
                <Avatar className="size-9">
                  <AvatarFallback>{getInitials(employee.name)}</AvatarFallback>
                </Avatar>
                <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="flex items-center gap-2 truncate font-medium text-sm">
                    {employee.name}
                    {employee.owner ? <Badge variant="secondary">{t("owner")}</Badge> : null}
                    {employee.you ? <Badge variant="outline">{t("you")}</Badge> : null}
                  </span>
                  <span className="truncate text-muted-foreground text-xs" dir="ltr">
                    {employee.email}
                  </span>
                </span>
                <span className="max-w-44 shrink-0 truncate text-muted-foreground text-sm">
                  {t(`jobTitles.${employee.position}`)}
                </span>
                <ChevronRight className="size-4 shrink-0 text-muted-foreground rtl:-scale-x-90" aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      </SettingsGroup>

      {canManage ? (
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
                    disabled={actions.revoke.isPending}
                    onClick={() => actions.revoke.mutate(invitation.id)}
                  >
                    {t("revoke")}
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </SettingsGroup>
      ) : null}

      <PositionsList employees={employees} />
      <AccessTable positions={team.data.positions} />

      {editing ? (
        <EmployeeDialog
          employee={editing}
          canManage={canManage}
          canTransfer={canTransfer}
          busy={actions.changeTitle.isPending || actions.remove.isPending || actions.transfer.isPending}
          onClose={() => setEditing(null)}
          positions={team.data.positions}
          onSave={(position: JobTitle, permissions) => {
            actions.changeTitle.mutate(
              { membershipId: editing.id, jobTitle: position, permissions },
              { onSuccess: () => setEditing(null) },
            );
          }}
          onRemove={() =>
            actions.remove.mutate(editing.id, { onSuccess: () => setEditing(null) })
          }
          onTransfer={() =>
            actions.transfer.mutate(editing.id, { onSuccess: () => setEditing(null) })
          }
        />
      ) : null}
      <InviteDialog
        open={inviting}
        busy={actions.invite.isPending}
        positions={team.data.positions}
        onOpenChange={setInviting}
        onInvite={(email, position, permissions) =>
          actions.invite.mutate(
            { email, jobTitle: position, permissions },
            { onSuccess: () => setInviting(false) },
          )
        }
      />
    </div>
  );
}
