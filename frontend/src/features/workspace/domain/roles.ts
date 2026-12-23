import type { Member, Project } from "./contract";
export const isAdmin = (member: Pick<Member, "role">) => member.role === "owner" || member.role === "admin";

/** A project's lead and admins edit or delete it; everyone can add tasks to it. */
export const canEditProject = (me: Member, project: Pick<Project, "lead_id">) =>
  isAdmin(me) || project.lead_id === me.id;

/** Admins change everyone's role except the owner's and their own. */
export const canManageMember = (me: Member, target: Member) =>
  isAdmin(me) && target.role !== "owner" && target.id !== me.id;
