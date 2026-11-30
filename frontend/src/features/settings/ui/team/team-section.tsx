"use client";

import { useState } from "react";

import { useTranslations } from "use-intl";

import { portalRoleOfPanel } from "@/features/identity/domain/portal-role";
import { usePanel } from "@/lib/panel-context";

import { type Employee, isJobTitle, isTeamPermission, type JobTitle, TEAM_LIMIT } from "../../domain/team";
import { useInvitations, useTeam, useTeamActions } from "../../model/team";
import { AccessTable } from "./access-table";
import { EmployeeDialog } from "./employee-dialog";
import { EmployeesGroup } from "./employees-group";
import { InvitationsGroup } from "./invitations-group";
import { InviteDialog } from "./invite-dialog";
import { PositionsList } from "./positions-list";
import { SupplierMinOrder } from "./supplier-min-order";

function employeeOf(member: {
  membership_id: string;
  full_name: string;
  email: string | null;
  job_title: string;
  permissions: string[];
  is_owner: boolean;
  is_you: boolean;
}): Employee {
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
  const minOrder = team.data.account.supplier?.min_order ?? 0;

  return (
    <div className="flex flex-col gap-6">
      {canManage && team.data.account.kind === "supplier" ? (
        <SupplierMinOrder key={minOrder} role={role} value={minOrder} />
      ) : null}
      <EmployeesGroup
        employees={employees}
        taken={taken}
        canManage={canManage}
        full={full}
        onInvite={() => setInviting(true)}
        onEdit={setEditing}
      />

      {canManage ? (
        <InvitationsGroup
          pending={pending}
          revoking={actions.revoke.isPending}
          onRevoke={(id) => actions.revoke.mutate(id)}
        />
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
          onRemove={() => actions.remove.mutate(editing.id, { onSuccess: () => setEditing(null) })}
          onTransfer={() => actions.transfer.mutate(editing.id, { onSuccess: () => setEditing(null) })}
        />
      ) : null}
      <InviteDialog
        open={inviting}
        busy={actions.invite.isPending}
        positions={team.data.positions}
        onOpenChange={setInviting}
        onInvite={(email, position, permissions) =>
          actions.invite.mutate({ email, jobTitle: position, permissions }, { onSuccess: () => setInviting(false) })
        }
      />
    </div>
  );
}
