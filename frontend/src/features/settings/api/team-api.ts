import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import type { JobTitle, TeamPermission } from "../domain/team";

export type AccountView = components["schemas"]["AccountView"];
export type TeamView = components["schemas"]["TeamView"];
export type MemberView = components["schemas"]["MemberView"];
export type InvitationView = components["schemas"]["InvitationView"];
export type AcceptedInvitationView = components["schemas"]["AcceptedInvitationView"];
export type PortalScope = "supplier" | "store";

/** The panel's account is chosen by the header; without it the backend picks the primary account. */
function headed(role: PortalScope | null): { headers?: { "X-Portal-Role": PortalScope } } {
  return role === null ? {} : { headers: { "X-Portal-Role": role } };
}

export async function readAccount(role: PortalScope | null): Promise<AccountView> {
  return dataOf(apiClient.GET("/v1/account", headed(role)));
}

export async function readTeam(role: PortalScope | null): Promise<TeamView> {
  return dataOf(apiClient.GET("/v1/account/team", headed(role)));
}

export function putAccountAvatar(role: PortalScope, image: Blob): Promise<AccountView> {
  return dataOf(
    apiClient.PUT("/v1/account/avatar", {
      ...headed(role),
      body: image as never,
      bodySerializer: (body: unknown) => body as Blob,
      headers: { "content-type": image.type },
    }),
  );
}

export function deleteAccountAvatar(role: PortalScope): Promise<AccountView> {
  return dataOf(apiClient.DELETE("/v1/account/avatar", headed(role)));
}

export async function changeMinOrder(role: PortalScope | null, minOrder: number): Promise<AccountView> {
  return dataOf(
    apiClient.PATCH("/v1/account/min-order", {
      ...headed(role),
      body: { min_order: minOrder },
    }),
  );
}

export async function changeJobTitle(
  membershipId: string,
  jobTitle: JobTitle,
  permissions: TeamPermission[],
  role: PortalScope | null,
): Promise<void> {
  await dataOf(
    apiClient.PATCH("/v1/account/team/{membership_id}", {
      ...headed(role),
      params: { path: { membership_id: membershipId } },
      body: { job_title: jobTitle, permissions },
    }),
  );
}

export async function removeMember(membershipId: string, role: PortalScope | null): Promise<void> {
  await dataOf(
    apiClient.DELETE("/v1/account/team/{membership_id}", {
      ...headed(role),
      params: { path: { membership_id: membershipId } },
    }),
  );
}

export async function transferOwnership(membershipId: string, role: PortalScope | null): Promise<void> {
  await dataOf(
    apiClient.POST("/v1/account/ownership/transfer", {
      ...headed(role),
      body: { membership_id: membershipId },
    }),
  );
}

export async function listInvitations(role: PortalScope | null): Promise<InvitationView[]> {
  const page = await dataOf(apiClient.GET("/v1/account/team/invitations", headed(role)));
  return page.items;
}

export async function inviteMember(
  email: string,
  jobTitle: JobTitle,
  permissions: TeamPermission[],
  role: PortalScope | null,
): Promise<InvitationView> {
  return dataOf(
    apiClient.POST("/v1/account/team/invitations", {
      ...headed(role),
      body: { email, job_title: jobTitle, permissions },
    }),
  );
}

export async function revokeInvitation(id: string, role: PortalScope | null): Promise<void> {
  await dataOf(
    apiClient.DELETE("/v1/account/team/invitations/{invitation_id}", {
      ...headed(role),
      params: { path: { invitation_id: id } },
    }),
  );
}

export async function acceptInvitation(token: string): Promise<AcceptedInvitationView> {
  return dataOf(
    apiClient.POST("/v1/account/invitations/{token}/accept", {
      params: { path: { token } },
    }),
  );
}
