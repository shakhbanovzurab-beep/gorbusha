import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { apiErrorDescription } from "@/lib/api/error-description";

import type { JobTitle, TeamPermission } from "../domain/team";
import {
  changeJobTitle,
  changeMinOrder,
  inviteMember,
  listInvitations,
  type PortalScope,
  readAccount,
  readTeam,
  removeMember,
  revokeInvitation,
  transferOwnership,
} from "../api/team-api";

const ACCOUNT_KEY = ["account"] as const;

export const teamKey = (role: PortalScope | null) => [...ACCOUNT_KEY, "team", role] as const;
export const invitationsKey = (role: PortalScope | null) =>
  [...ACCOUNT_KEY, "invitations", role] as const;

/** The account the current panel works in. */
export function useAccount(role: PortalScope | null) {
  return useQuery({
    queryKey: [...ACCOUNT_KEY, "view", role],
    queryFn: () => readAccount(role),
    enabled: role !== null,
  });
}

/** The active team and the position matrix; re-read when an action lands. */
export function useTeam(role: PortalScope | null) {
  return useQuery({
    queryKey: teamKey(role),
    queryFn: () => readTeam(role),
    enabled: role !== null,
  });
}

export function useInvitations(role: PortalScope | null, enabled = true) {
  return useQuery({
    queryKey: invitationsKey(role),
    queryFn: () => listInvitations(role),
    enabled: role !== null && enabled,
  });
}

/** Team writes: the list and the invitations are re-read after every successful action. */
export function useTeamActions(role: PortalScope | null) {
  const client = useQueryClient();
  const t = useTranslations("settingsTeam");

  const done = (message: string) => {
    void client.invalidateQueries({ queryKey: ACCOUNT_KEY });
    toast.success(message);
  };
  const failed = (error: unknown) => toast.error(t("actionFailed"), { description: apiErrorDescription(error) });

  const changeTitle = useMutation({
    mutationFn: ({
      membershipId,
      jobTitle,
      permissions,
    }: {
      membershipId: string;
      jobTitle: JobTitle;
      permissions: TeamPermission[];
    }) => changeJobTitle(membershipId, jobTitle, permissions, role),
    onSuccess: () => done(t("updated")),
    onError: failed,
  });
  const remove = useMutation({
    mutationFn: (membershipId: string) => removeMember(membershipId, role),
    onSuccess: () => done(t("removed")),
    onError: failed,
  });
  const transfer = useMutation({
    mutationFn: (membershipId: string) => transferOwnership(membershipId, role),
    onSuccess: () => done(t("transferred")),
    onError: failed,
  });
  const minOrder = useMutation({
    mutationFn: (value: number) => changeMinOrder(role, value),
    onSuccess: () => done(t("minOrderSaved")),
    onError: (error: unknown) =>
      toast.error(t("minOrderFailed"), { description: apiErrorDescription(error) }),
  });
  const invite = useMutation({
    mutationFn: ({
      email,
      jobTitle,
      permissions,
    }: {
      email: string;
      jobTitle: JobTitle;
      permissions: TeamPermission[];
    }) => inviteMember(email, jobTitle, permissions, role),
    onSuccess: () => done(t("added")),
    onError: failed,
  });
  const revoke = useMutation({
    mutationFn: (id: string) => revokeInvitation(id, role),
    onSuccess: () => done(t("invitationRevoked")),
    onError: failed,
  });

  return { changeTitle, remove, transfer, invite, revoke, minOrder };
}
