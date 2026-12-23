import type { MeetingParticipant, Visibility } from "./content-contract";
import type { Member } from "./contract";
import type { KnowledgeAccess } from "./knowledge-contract";

type Shareable = { organizer_id: string; participants: MeetingParticipant[]; visibility: Visibility };

/** The access rule the API applies: the organizer, the members who took part, the team, or everyone. */
export function canSee(member: Pick<Member, "id" | "team_ids">, meeting: Shareable) {
  const { level, team_id } = meeting.visibility;
  if (meeting.organizer_id === member.id || level === "workspace") return true;
  if (meeting.participants.some((p) => p.member_id === member.id)) return true;
  return level === "team" && team_id !== null && member.team_ids.includes(team_id);
}

/* ---------- Knowledge: for everyone, or for one team ---------- */

/** Knowledge for everyone, or for a team the member is in; admins see all of it, and so does who added it. */
export const canUseKnowledge = (
  member: Pick<Member, "id" | "team_ids">,
  admin: boolean,
  item: { access: KnowledgeAccess; added_by: string },
) =>
  item.access.level === "workspace" ||
  admin ||
  item.added_by === member.id ||
  (item.access.team_id !== null && member.team_ids.includes(item.access.team_id));
